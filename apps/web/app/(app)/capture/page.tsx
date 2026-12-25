"use client";

import {
  useEffect,
  useRef,
  useState,
  type ChangeEvent,
  type FormEvent,
} from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  AlertIcon,
  CameraIcon,
  CheckIcon,
  ImageIcon,
  InfoIcon,
  PlusIcon,
  RefreshIcon,
  SparklesIcon,
  TrashIcon,
  XIcon,
} from "@/components/Icons";
import {
  ApiError,
  analyzeMeal,
  createDemoMeal,
  friendlyApiError,
  getJob,
  getKitchenware,
} from "@/lib/api";
import { clamp } from "@/lib/format";
import { newId } from "@/lib/ids";
import { MEAL_CATEGORIES, inferMealCategory, providerLabel } from "@/lib/meal";
import {
  MAX_PHOTO_BYTES,
  MAX_PHOTO_MB,
  maxPhotosForScaleMode,
  prepareImage,
} from "@/lib/image";
import type {
  Job,
  KitchenwareItem,
  MealCategory,
  PhotoRole,
  ScaleMode,
} from "@/lib/types";
import styles from "./capture.module.css";

type UploadStage = "" | "preparing" | "uploading";

interface DraftPhoto {
  key: string;
  file: File;
  previewUrl: string;
  role: PhotoRole;
}

const SCALE_OPTIONS: { value: ScaleMode; label: string; hint: string }[] = [
  { value: "auto", label: "Auto", hint: "Use a scale if visible" },
  { value: "manual", label: "Manual", hint: "Type a weight" },
  { value: "cumulative", label: "Cumulative", hint: "Total, then next item" },
  { value: "direct", label: "Direct", hint: "Each item weighed" },
  { value: "none", label: "No scale", hint: "Use presets only" },
];

const STAGES = [
  {
    key: "reading",
    label: "Reading the photo",
    detail: "Finding the dishes on the plate.",
  },
  {
    key: "matching",
    label: "Matching foods",
    detail: "Checking your foods and the local database.",
  },
  {
    key: "calculating",
    label: "Adding it up",
    detail: "Portions, oil, and a range.",
  },
];

const ROLE_LABELS: Record<string, string> = {
  top_down: "Plate",
  angle_45: "45°",
  scale: "Scale",
  label: "Label",
  leftover: "Leftovers",
  other: "Other",
};

const EVIDENCE_ROLE_OPTIONS: { value: PhotoRole; label: string }[] = [
  { value: "angle_45", label: "45° view" },
  { value: "top_down", label: "Another plate" },
  { value: "scale", label: "Scale" },
  { value: "label", label: "Label" },
  { value: "leftover", label: "Leftovers" },
  { value: "other", label: "Other" },
];

function stageIndex(stage: string | undefined): number {
  switch (stage) {
    case "grounding":
      return 1;
    case "calculating":
      return 2;
    case "done":
      return 3;
    default:
      return 0;
  }
}

export default function CapturePage() {
  const router = useRouter();
  const mainCameraRef = useRef<HTMLInputElement>(null);
  const mainGalleryRef = useRef<HTMLInputElement>(null);
  const evidenceCameraRef = useRef<HTMLInputElement>(null);
  const evidenceGalleryRef = useRef<HTMLInputElement>(null);
  const previewUrls = useRef<Set<string>>(new Set());
  const idempotencyRef = useRef<{
    key: string;
    fingerprint: string;
    eatenAt: string;
  } | null>(null);

  const [mainPhoto, setMainPhoto] = useState<DraftPhoto | null>(null);
  const [evidence, setEvidence] = useState<DraftPhoto[]>([]);
  const [evidenceRole, setEvidenceRole] = useState<PhotoRole>("angle_45");
  const [mealCategory, setMealCategory] = useState<MealCategory | null>(null);
  const [categoryTouched, setCategoryTouched] = useState(false);
  const [note, setNote] = useState("");
  const [scaleMode, setScaleMode] = useState<ScaleMode>("auto");
  const [manualWeights, setManualWeights] = useState([
    { hint: "", grams: "" },
  ]);
  const [kitchenware, setKitchenware] = useState<KitchenwareItem[]>([]);
  const [selectedKitchenware, setSelectedKitchenware] = useState<string[]>([]);
  const [kitchenwareError, setKitchenwareError] = useState("");

  const [fileError, setFileError] = useState("");
  const [submitError, setSubmitError] = useState("");
  const [uploadStage, setUploadStage] = useState<UploadStage>("");
  const [demoBusy, setDemoBusy] = useState(false);
  const [demoError, setDemoError] = useState("");

  const [jobId, setJobId] = useState<string | null>(null);
  const [mealId, setMealId] = useState<string | null>(null);
  const [jobState, setJobState] = useState<Job | null>(null);
  const [jobNotice, setJobNotice] = useState("");
  const [jobFailure, setJobFailure] = useState("");

  const allPhotos = mainPhoto ? [mainPhoto, ...evidence] : evidence;
  const submitting = uploadStage !== "";
  const photoLimit = maxPhotosForScaleMode();
  const atPhotoLimit = allPhotos.length >= photoLimit;
  const overPhotoLimit = allPhotos.length > photoLimit;

  useEffect(() => {
    const urls = previewUrls.current;
    return () => {
      urls.forEach((url) => URL.revokeObjectURL(url));
      urls.clear();
    };
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setMealCategory((current) => current ?? inferMealCategory());
    }, 0);
    return () => window.clearTimeout(timer);
  }, []);

  useEffect(() => {
    let cancelled = false;
    getKitchenware().then(
      (items) => {
        if (!cancelled) setKitchenware(items);
      },
      (fetchError: unknown) => {
        if (cancelled) return;
        if (!(fetchError instanceof ApiError && fetchError.status === 401)) {
          setKitchenwareError(
            "Kitchenware presets aren't available right now. You can still analyze the meal.",
          );
        }
      },
    );
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!jobId) return;
    window.scrollTo({ top: 0 });
    let cancelled = false;
    let timer: number | undefined;
    let failures = 0;

    const tick = async () => {
      try {
        const job = await getJob(jobId);
        if (cancelled) return;
        failures = 0;
        setJobState(job);
        setJobNotice("");

        if (job.status === "done") {
          const target = job.meal_id || mealId;
          if (target) router.push(`/meals/${encodeURIComponent(target)}`);
          return;
        }
        if (job.status === "failed") {
          // A terminal failure needs a fresh idempotency key to retry.
          idempotencyRef.current = null;
          setJobFailure(
            job.error?.message ||
              "The analysis stopped before it could finish. Your photo and note are still here.",
          );
          return;
        }
        timer = window.setTimeout(() => void tick(), 1000);
      } catch (pollError) {
        if (cancelled) return;
        if (pollError instanceof ApiError && pollError.status === 401) return;
        failures += 1;
        if (failures >= 5) {
          setJobFailure(
            "Lost connection while analyzing. Your draft is still here — try again when you're back online.",
          );
          return;
        }
        setJobNotice("Connection dropped. Retrying…");
        timer = window.setTimeout(() => void tick(), 1500);
      }
    };

    void tick();
    return () => {
      cancelled = true;
      if (timer) window.clearTimeout(timer);
    };
  }, [jobId, mealId, router]);

  const trackPreview = (file: File, role: PhotoRole): DraftPhoto => {
    const previewUrl = URL.createObjectURL(file);
    previewUrls.current.add(previewUrl);
    return {
      key: newId("photo"),
      file,
      previewUrl,
      role,
    };
  };

  const releasePreview = (photo: DraftPhoto) => {
    URL.revokeObjectURL(photo.previewUrl);
    previewUrls.current.delete(photo.previewUrl);
  };

  const validateFile = (file: File): string | null => {
    if (!file.type.startsWith("image/")) {
      return "Choose a photo from the camera or gallery.";
    }
    if (file.size > MAX_PHOTO_BYTES) {
      return `That photo is over ${MAX_PHOTO_MB} MB. Try a smaller photo or lower camera resolution.`;
    }
    return null;
  };

  const filesFrom = (event: ChangeEvent<HTMLInputElement>): File[] => {
    const files = Array.from(event.target.files ?? []);
    event.target.value = "";
    return files;
  };

  /**
   * Validate a batch against the per-meal limit and track a preview for each
   * accepted file. Overflow and invalid files are reported once, not silently
   * dropped.
   */
  const stageFiles = (
    files: File[],
    role: PhotoRole,
    baseCount: number,
  ): DraftPhoto[] => {
    const messages: string[] = [];
    const valid: File[] = [];
    for (const file of files) {
      const problem = validateFile(file);
      if (problem) messages.push(problem);
      else valid.push(file);
    }
    const limit = maxPhotosForScaleMode();
    const accepted = valid.slice(0, Math.max(0, limit - baseCount));
    if (accepted.length < valid.length) {
      messages.push(`Up to ${limit} photos fit per meal; extra photos were skipped.`);
    }
    setFileError(messages[0] ?? "");
    return accepted.map((file) => trackPreview(file, role));
  };

  // Main camera (single shot) or gallery multi-select. The first file is the
  // top-down photo; any extras from the same selection become evidence.
  const onMainFiles = (event: ChangeEvent<HTMLInputElement>) => {
    const files = filesFrom(event);
    if (files.length === 0) return;
    const problem = validateFile(files[0]);
    if (problem) {
      setFileError(problem);
      return;
    }
    const extras = stageFiles(files.slice(1), "other", 1 + evidence.length);
    if (mainPhoto) releasePreview(mainPhoto);
    setMainPhoto(trackPreview(files[0], "top_down"));
    if (extras.length > 0) setEvidence((current) => [...current, ...extras]);
  };

  // Evidence camera (one per tap, repeatable) or gallery multi-select; all
  // files in one batch take the selected role.
  const onEvidenceFiles = (event: ChangeEvent<HTMLInputElement>) => {
    const files = filesFrom(event);
    if (files.length === 0) return;
    const base = (mainPhoto ? 1 : 0) + evidence.length;
    const staged = stageFiles(files, evidenceRole, base);
    if (staged.length > 0) setEvidence((current) => [...current, ...staged]);
  };

  const setEvidencePhotoRole = (photo: DraftPhoto, role: PhotoRole) => {
    setEvidence((current) =>
      current.map((item) => (item.key === photo.key ? { ...item, role } : item)),
    );
  };

  const makeMainPhoto = (photo: DraftPhoto) => {
    if (!mainPhoto) return;
    const previousMain = mainPhoto;
    setMainPhoto({ ...photo, role: "top_down" });
    setEvidence((current) =>
      current.map((item) =>
        item.key === photo.key ? { ...previousMain, role: "angle_45" } : item,
      ),
    );
  };

  const removeMain = () => {
    if (!mainPhoto) return;
    releasePreview(mainPhoto);
    for (const photo of evidence) releasePreview(photo);
    setEvidence([]);
    setMainPhoto(null);
  };

  const removeEvidence = (photo: DraftPhoto) => {
    releasePreview(photo);
    setEvidence((current) => current.filter((item) => item.key !== photo.key));
  };

  const addWeightRow = () => {
    setManualWeights((current) =>
      current.length >= 4 ? current : [...current, { hint: "", grams: "" }],
    );
  };

  const updateWeight = (index: number, field: "hint" | "grams", value: string) => {
    setManualWeights((current) =>
      current.map((row, rowIndex) =>
        rowIndex === index ? { ...row, [field]: value } : row,
      ),
    );
  };

  const removeWeightRow = (index: number) => {
    setManualWeights((current) =>
      current.length <= 1 ? current : current.filter((_, i) => i !== index),
    );
  };

  const toggleKitchenware = (id: string) => {
    setSelectedKitchenware((current) =>
      current.includes(id) ? current.filter((item) => item !== id) : [...current, id],
    );
  };

  const draftFingerprint = () =>
    JSON.stringify({
      note: note.trim(),
      mealCategory,
      categoryTouched,
      scaleMode,
      kitchenware: [...selectedKitchenware].sort(),
      weights: manualWeights.map((row) => `${row.hint.trim()}:${row.grams.trim()}`),
      photos: allPhotos.map(
        (photo) =>
          `${photo.role}:${photo.file.name}:${photo.file.size}:${photo.file.lastModified}`,
      ),
    });

  const submit = async (event?: FormEvent<HTMLFormElement>) => {
    event?.preventDefault();
    if (submitting) return;
    if (allPhotos.length === 0) {
      setSubmitError("Add a top-down photo first, or try the demo meal.");
      return;
    }
    const limit = maxPhotosForScaleMode();
    if (allPhotos.length > limit) {
      setSubmitError(
        `Up to ${limit} photos per meal. Remove ${allPhotos.length - limit} to continue.`,
      );
      return;
    }

    // The idempotency payload hash includes metadata (including eaten_at) and
    // photo bytes. Keep both stable across retries of the same draft.
    const fingerprint = draftFingerprint();
    if (!idempotencyRef.current || idempotencyRef.current.fingerprint !== fingerprint) {
      idempotencyRef.current = {
        key: newId("idem"),
        fingerprint,
        eatenAt: new Date().toISOString(),
      };
    }
    const submission = idempotencyRef.current;

    setSubmitError("");
    setFileError("");
    setUploadStage("preparing");

    try {
      const prepared = await Promise.all(
        allPhotos.map(async (photo) => {
          const maxEdge =
            photo.role === "scale" || photo.role === "label" ? 1280 : 1024;
          const result = await prepareImage(photo.file, maxEdge);
          return { ...result, role: photo.role };
        }),
      );

      setUploadStage("uploading");
      const form = new FormData();
      prepared.forEach((photo, index) => {
        // Stable filenames keep a retry byte-identical for the same draft, so
        // the idempotency key cannot conflict with itself.
        const extension =
          photo.blob.type === "image/png"
            ? "png"
            : photo.blob.type === "image/jpeg"
              ? "jpg"
              : "webp";
        form.append(
          "photos",
          photo.blob,
          `gramlens-${photo.role}-${index + 1}.${extension}`,
        );
      });

      const weights = manualWeights
        .map((row, index) => ({
          temp_id_or_hint: row.hint.trim() || `item_${index + 1}`,
          grams: Number(row.grams),
        }))
        .filter((row) => Number.isFinite(row.grams) && row.grams > 0);

      const metadata = {
        note: note.trim(),
        eaten_at: submission.eatenAt,
        ...(categoryTouched && mealCategory
          ? { meal_category: mealCategory }
          : {}),
        photos: prepared.map((photo, index) => ({
          photo_id: `p${index + 1}`,
          role: photo.role,
        })),
        scale_mode: scaleMode,
        manual_weights: scaleMode === "manual" ? weights : [],
        kitchenware_ids: selectedKitchenware,
        idempotency_key: submission.key,
      };

      form.append("metadata", JSON.stringify(metadata));
      const response = await analyzeMeal(form);

      setMealId(response.meal_id);
      setJobState({
        job_id: response.job_id,
        meal_id: response.meal_id,
        status: "queued",
        stage: "uploaded",
        progress: 0.05,
      });
      setJobFailure("");
      setJobNotice("");
      setJobId(response.job_id);
    } catch (submitFailure) {
      if (
        submitFailure instanceof ApiError &&
        submitFailure.code === "idempotency_conflict"
      ) {
        idempotencyRef.current = null;
        setSubmitError(
          "This draft was already submitted with different details. Submit again to start a fresh analysis.",
        );
      } else {
        setSubmitError(
          friendlyApiError(
            submitFailure,
            "The upload didn't finish. Your draft is still here — try again.",
          ),
        );
      }
    } finally {
      setUploadStage("");
    }
  };

  const resetJob = () => {
    setJobId(null);
    setMealId(null);
    setJobState(null);
    setJobNotice("");
    setJobFailure("");
  };

  const retryJob = () => {
    // A failed job cannot be resumed through the same idempotency key; use a
    // fresh key while keeping every photo and form field intact.
    idempotencyRef.current = null;
    resetJob();
    void submit();
  };

  const cancelJob = () => {
    resetJob();
    setJobNotice("");
  };

  const runDemo = async () => {
    setDemoBusy(true);
    setDemoError("");
    try {
      const demo = await createDemoMeal();
      const target = demo.meal?.id ?? demo.meal_id ?? demo.id;
      if (!target) throw new Error("Demo response was missing a meal id.");
      router.push(`/meals/${encodeURIComponent(target)}`);
    } catch (demoFailure) {
      if (
        demoFailure instanceof ApiError &&
        (demoFailure.status === 403 || demoFailure.status === 404)
      ) {
        setDemoError("Demo meals aren't available on this deployment.");
      } else {
        setDemoError(
          friendlyApiError(demoFailure, "The demo meal couldn't be created."),
        );
      }
    } finally {
      setDemoBusy(false);
    }
  };

  if (jobId) {
    const index = stageIndex(jobState?.stage);
    const progress =
      typeof jobState?.progress === "number"
        ? clamp(jobState.progress, 0.03, 1)
        : [0.18, 0.55, 0.84][Math.min(index, 2)];

    return (
      <div className={`${styles.page} fadeIn`}>
        <header className={styles.header}>
          <p className="pageKicker">Analyzing</p>
          <h1 className="pageTitle">
            {jobFailure ? "Analysis didn't finish" : "Reading your meal"}
          </h1>
          <p className="pageSubtitle">
            {jobFailure
              ? "Nothing was saved. Your photo and note are still here."
              : "Keep this tab open. You can cancel to edit the draft."}
          </p>
        </header>

        {jobFailure ? (
          <section className={`card ${styles.failureCard}`} role="alert">
            <span className={styles.failureIcon} aria-hidden="true">
              <AlertIcon size={26} />
            </span>
            <h2>Couldn&apos;t finish this one</h2>
            <p>{jobFailure}</p>
            <button
              type="button"
              className="btn btnPrimary btnBlock"
              onClick={retryJob}
            >
              <RefreshIcon size={18} />
              Try again
            </button>
            <button type="button" className="btn btnSecondary btnBlock" onClick={cancelJob}>
              Back to draft
            </button>
            <p className="tiny muted">
              Trying again starts a new analysis with the same photos.
            </p>
          </section>
        ) : (
          <>
            <section className={`card ${styles.progressCard}`} aria-busy="true">
              <div className={styles.progressHead}>
                <span className={`badge ${jobState?.provider ? "badgeBrand" : "badgeNeutral"}`}>
                  {jobState?.provider
                    ? `Provider: ${providerLabel(jobState.provider)}`
                    : "Queued"}
                </span>
                <span className="tiny muted">
                  {Math.round(progress * 100)}%
                </span>
              </div>
              <div
                className={styles.progressTrack}
                role="progressbar"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={Math.round(progress * 100)}
                aria-label="Analysis progress"
              >
                <span
                  className={styles.progressFill}
                  style={{ width: `${Math.max(8, progress * 100)}%` }}
                />
              </div>

              <ol className={styles.stageList}>
                {STAGES.map((stage, stageNumber) => {
                  const complete = stageNumber < index;
                  const active = stageNumber === index;
                  return (
                    <li
                      key={stage.key}
                      className={`${styles.stage} ${active ? styles.stageActive : ""} ${
                        complete ? styles.stageComplete : ""
                      }`}
                    >
                      <span className={styles.stageMark} aria-hidden="true">
                        {complete ? (
                          <CheckIcon size={16} />
                        ) : active ? (
                          <span className={styles.spinner} />
                        ) : (
                          <span className={styles.stageDot} />
                        )}
                      </span>
                      <span>
                        <span className={styles.stageLabel}>{stage.label}</span>
                        <span className={styles.stageDetail}>{stage.detail}</span>
                      </span>
                    </li>
                  );
                })}
              </ol>

              {jobState?.message ? (
                <p className={styles.jobMessage}>{jobState.message}</p>
              ) : null}
              {jobNotice ? (
                <div className="notice noticeWarning" role="status" style={{ marginTop: 12 }}>
                  <InfoIcon size={17} />
                  <span>{jobNotice}</span>
                </div>
              ) : null}

              <p className={styles.progressHint}>
                Usually 5–15 seconds. Keep this tab open.
              </p>
            </section>

            <button
              type="button"
              className="btn btnGhost btnBlock"
              onClick={cancelJob}
              style={{ marginTop: 12 }}
            >
              <XIcon size={17} />
              Cancel and edit draft
            </button>
            <p className={styles.cancelNote}>
              Nothing is saved until you review it.
            </p>
          </>
        )}
      </div>
    );
  }

  return (
    <div className={`${styles.page} fadeIn`}>
      <header className={styles.header}>
        <h1 className="pageTitle">Log a meal</h1>
        <p className="pageSubtitle">One photo of the plate is enough.</p>
      </header>

      {submitError ? (
        <div className="inlineError" role="alert" style={{ marginBottom: 14 }}>
          {submitError}{" "}
          <button
            type="button"
            className="btn btnSecondary btnSmall"
            onClick={() => void submit()}
            style={{ marginLeft: 8 }}
          >
            Retry
          </button>
        </div>
      ) : null}

      {fileError ? (
        <div className="notice noticeDanger" role="alert" style={{ marginBottom: 14 }}>
          <AlertIcon size={18} />
          <span>{fileError}</span>
        </div>
      ) : null}

      <form onSubmit={submit} className={styles.form}>
        <section className={`card cardPad ${styles.photoCard}`} aria-labelledby="photo-heading">
          <div className={styles.sectionHead}>
            <div>
              <h2 id="photo-heading" className={styles.sectionTitle}>
                Photos
              </h2>
              <p className="helpText">
                Top-down is enough. Add another plate, a 45° view, scale or label if you
                have them.
                {allPhotos.length > 0
                  ? ` ${allPhotos.length}/${photoLimit} added.`
                  : ""}
              </p>
            </div>
          </div>

          <input
            ref={mainCameraRef}
            type="file"
            accept="image/*"
            capture="environment"
            className="srOnly"
            tabIndex={-1}
            onChange={onMainFiles}
            aria-label="Take a top-down meal photo"
          />
          <input
            ref={mainGalleryRef}
            type="file"
            accept="image/*"
            multiple
            className="srOnly"
            tabIndex={-1}
            onChange={onMainFiles}
            aria-label="Choose one or more meal photos"
          />

          {mainPhoto ? (
            <div className={styles.mainPreview}>
              <img src={mainPhoto.previewUrl} alt="Top-down meal preview" />
              <span className={styles.previewBadge}>Main photo</span>
              <div className={styles.previewActions}>
                <button
                  type="button"
                  className={styles.previewButton}
                  onClick={() => mainCameraRef.current?.click()}
                >
                  <RefreshIcon size={16} />
                  Retake
                </button>
                <button
                  type="button"
                  className={styles.previewButton}
                  onClick={removeMain}
                >
                  <TrashIcon size={16} />
                  Remove
                </button>
              </div>
            </div>
          ) : (
            <div className={styles.captureEmpty}>
              <span className={styles.captureIcon} aria-hidden="true">
                <CameraIcon size={30} />
              </span>
              <p className={styles.captureTitle}>Take a photo of the plate</p>
              <p className="helpText">
                Straight down, plate fully in frame. You can add more photos next.
              </p>
              <div className="btnRow" style={{ width: "100%", maxWidth: 340 }}>
                <button
                  type="button"
                  className="btn btnPrimary"
                  onClick={() => mainCameraRef.current?.click()}
                >
                  <CameraIcon size={18} />
                  Take photo
                </button>
                <button
                  type="button"
                  className="btn btnSecondary"
                  onClick={() => mainGalleryRef.current?.click()}
                >
                  <ImageIcon size={18} />
                  Choose photos
                </button>
              </div>
            </div>
          )}

          {mainPhoto ? (
            <div className={styles.evidenceBlock}>
              <input
                ref={evidenceCameraRef}
                type="file"
                accept="image/*"
                capture="environment"
                className="srOnly"
                tabIndex={-1}
                onChange={onEvidenceFiles}
                aria-label="Take another meal photo"
              />
              <input
                ref={evidenceGalleryRef}
                type="file"
                accept="image/*"
                multiple
                className="srOnly"
                tabIndex={-1}
                onChange={onEvidenceFiles}
                aria-label="Choose more meal photos"
              />

              {evidence.length > 0 ? (
                <ul className={styles.photoList}>
                  {evidence.map((photo) => (
                    <li key={photo.key} className={styles.photoItem}>
                      <img src={photo.previewUrl} alt="" width={58} height={58} />
                      <div className={styles.photoItemBody}>
                        <select
                          className="select"
                          value={photo.role}
                          onChange={(event) =>
                            setEvidencePhotoRole(
                              photo,
                              event.target.value as PhotoRole,
                            )
                          }
                          aria-label={`Photo type for ${photo.file.name}`}
                        >
                          {EVIDENCE_ROLE_OPTIONS.map((option) => (
                            <option key={option.value} value={option.value}>
                              {option.label}
                            </option>
                          ))}
                        </select>
                        <button
                          type="button"
                          className={styles.tileLink}
                          onClick={() => makeMainPhoto(photo)}
                        >
                          Make main photo
                        </button>
                      </div>
                      <button
                        type="button"
                        className="iconButton"
                        onClick={() => removeEvidence(photo)}
                        aria-label={`Remove ${ROLE_LABELS[photo.role] ?? photo.role} photo`}
                      >
                        <TrashIcon size={17} />
                      </button>
                    </li>
                  ))}
                </ul>
              ) : null}

              <div className={styles.addPhotoRow}>
                <label className="fieldLabel" htmlFor="photo-role">
                  Add photos as
                </label>
                <select
                  id="photo-role"
                  className="select"
                  value={evidenceRole}
                  onChange={(event) =>
                    setEvidenceRole(event.target.value as PhotoRole)
                  }
                >
                  {EVIDENCE_ROLE_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className={styles.addPhotoButtons}>
                <button
                  type="button"
                  className="btn btnSecondary btnSmall"
                  disabled={atPhotoLimit}
                  onClick={() => evidenceCameraRef.current?.click()}
                >
                  <CameraIcon size={16} />
                  Take photo
                </button>
                <button
                  type="button"
                  className="btn btnSecondary btnSmall"
                  disabled={atPhotoLimit}
                  onClick={() => evidenceGalleryRef.current?.click()}
                >
                  <ImageIcon size={16} />
                  Choose photos
                </button>
              </div>

              {overPhotoLimit ? (
                <p className="inlineError" role="alert">
                  Up to {photoLimit} photos per meal. Remove{" "}
                  {allPhotos.length - photoLimit}.
                </p>
              ) : !atPhotoLimit && allPhotos.length >= photoLimit - 1 ? (
                <p className="helpText" style={{ marginTop: 10 }}>
                  One photo slot left.
                </p>
              ) : null}
            </div>
          ) : null}
        </section>

        <section className={`card cardPad ${styles.detailsCard}`} aria-labelledby="details-heading">
          <h2 id="details-heading" className={styles.sectionTitle}>
            Meal details
          </h2>

          <div className="field" style={{ marginTop: 16 }}>
            <span className="fieldLabel">Meal</span>
            <div
              className="chipRow"
              role="radiogroup"
              aria-label="Meal category"
              style={{ marginTop: 7 }}
            >
              {MEAL_CATEGORIES.map((category) => (
                <button
                  key={category.value}
                  type="button"
                  role="radio"
                  aria-checked={mealCategory === category.value}
                  className="chip"
                  onClick={() => {
                    setMealCategory(category.value);
                    setCategoryTouched(true);
                  }}
                >
                  {category.label}
                </button>
              ))}
            </div>
          </div>

          <div className="field" style={{ marginTop: 16 }}>
            <label className="fieldLabel" htmlFor="meal-note">
              Note <span className="muted tiny">optional</span>
            </label>
            <textarea
              id="meal-note"
              className="textarea"
              value={note}
              onChange={(event) => setNote(event.target.value)}
              maxLength={500}
              placeholder="2 helpings of dal, 1 bowl rice, less oil"
              rows={2}
            />
            <div className="spread">
              <p className="helpText">Dish names, helpings, or how it was cooked.</p>
              <span className="tiny muted">{note.length}/500</span>
            </div>
          </div>

          <details className={styles.portionDetails}>
            <summary className={styles.portionSummary}>
              <span>Portions and scale</span>
              <span className="tiny muted">weights, cookware</span>
            </summary>
            <fieldset className={styles.fieldset}>
              <legend className={styles.legend}>Scale</legend>
              <div className="chipRow" role="radiogroup" aria-label="Scale mode">
                {SCALE_OPTIONS.map((option) => (
                  <button
                    key={option.value}
                    type="button"
                    role="radio"
                    aria-checked={scaleMode === option.value}
                    className="chip"
                    onClick={() => setScaleMode(option.value)}
                  >
                    {option.label}
                  </button>
                ))}
              </div>
              <p className="helpText">
                {scaleMode === "auto"
                  ? "Uses a scale if one is in the photo."
                  : scaleMode === "manual"
                    ? "Type the weights you measured."
                    : scaleMode === "cumulative"
                      ? "Readings are running totals."
                      : scaleMode === "direct"
                        ? "Each reading is one item."
                        : "Estimates portions from the photo."}
              </p>

              {scaleMode === "manual" ? (
                <div className={styles.weights}>
                  {manualWeights.map((row, index) => (
                    <div key={index} className={styles.weightRow}>
                      <input
                        className="input"
                        value={row.hint}
                        onChange={(event) =>
                          updateWeight(index, "hint", event.target.value)
                        }
                        placeholder={`Dish ${index + 1} (e.g. dal)`}
                        aria-label={`Dish hint for weight ${index + 1}`}
                      />
                      <div className={styles.weightInputWrap}>
                        <input
                          className={`input ${styles.weightInput}`}
                          value={row.grams}
                          onChange={(event) =>
                            updateWeight(index, "grams", event.target.value)
                          }
                          inputMode="decimal"
                          type="number"
                          min="1"
                          max="5000"
                          step="1"
                          placeholder="g"
                          aria-label={`Grams for weight ${index + 1}`}
                        />
                        <span className={styles.weightUnit}>g</span>
                      </div>
                      {manualWeights.length > 1 ? (
                        <button
                          type="button"
                          className="iconButton"
                          onClick={() => removeWeightRow(index)}
                          aria-label={`Remove weight ${index + 1}`}
                        >
                          <TrashIcon size={17} />
                        </button>
                      ) : null}
                    </div>
                  ))}
                  <button
                    type="button"
                    className="btn btnGhost btnSmall"
                    onClick={addWeightRow}
                    disabled={manualWeights.length >= 4}
                  >
                    <PlusIcon size={16} />
                    Add another weight
                  </button>
                </div>
              ) : null}
            </fieldset>

            <fieldset className={styles.fieldset}>
              <legend className={styles.legend}>Cookware</legend>
              {kitchenware.length > 0 ? (
                <>
                  <div className="chipRow">
                    {kitchenware.map((item) => (
                      <button
                        key={item.id}
                        type="button"
                        className="chip"
                        aria-pressed={selectedKitchenware.includes(item.id)}
                        onClick={() => toggleKitchenware(item.id)}
                      >
                        <span className="chipDot" aria-hidden="true" />
                        {item.label}
                      </button>
                    ))}
                  </div>
                  <p className="helpText">Pick what&apos;s in the photo.</p>
                </>
              ) : (
                <p className="helpText">
                  {kitchenwareError || "Portions will be estimated from the photo."}
                </p>
              )}
            </fieldset>
          </details>
        </section>

        <div className={styles.submitBlock}>
          {uploadStage ? (
            <div className="stack" role="status" style={{ gap: 7 }}>
              <div className="notice">
                <SparklesIcon size={18} />
                <span>
                  {uploadStage === "preparing"
                    ? `Preparing ${allPhotos.length} photo${allPhotos.length === 1 ? "" : "s"}…`
                    : "Uploading…"}
                </span>
              </div>
              <div className={styles.uploadTrack} aria-hidden="true">
                <span className={styles.uploadFill} />
              </div>
            </div>
          ) : null}
          <button
            type="submit"
            className="btn btnPrimary btnBlock"
            disabled={submitting || allPhotos.length === 0}
          >
            <SparklesIcon size={20} />
            {submitting
              ? uploadStage === "preparing"
                ? "Preparing photos…"
                : "Uploading…"
              : allPhotos.length === 0
                ? "Add a photo first"
                : allPhotos.length > 1
                  ? `Analyze ${allPhotos.length} photos`
                  : "Analyze photo"}
          </button>
          <p className={styles.submitNote}>
            Photos are resized and location data removed. Nothing is saved until you
            review it. <Link href="/privacy">Privacy</Link>
          </p>
        </div>

        {process.env.NEXT_PUBLIC_DEV_TOOLS === "1" && allPhotos.length === 0 ? (
          <section className={`card ${styles.demoCard}`} aria-labelledby="demo-heading">
            <div className={styles.demoHead}>
              <span className={styles.demoIcon} aria-hidden="true">
                <SparklesIcon size={20} />
              </span>
              <div>
                <h2 id="demo-heading" className={styles.demoTitle}>
                  Demo meal
                </h2>
                <p className="helpText">
                  A clearly labelled sample meal for trying review — no photos and no AI
                  call. Development only.
                </p>
              </div>
            </div>
            <button
              type="button"
              className="btn btnSecondary btnBlock"
              onClick={() => void runDemo()}
              disabled={demoBusy || submitting}
            >
              {demoBusy ? "Creating demo…" : "Create demo meal"}
            </button>
            {demoError ? (
              <p className="errorText" role="alert">
                {demoError}
              </p>
            ) : null}
          </section>
        ) : null}

      </form>
    </div>
  );
}
