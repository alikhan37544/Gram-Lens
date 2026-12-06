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
  ScaleIcon,
  SparklesIcon,
  TagIcon,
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
  getProfile,
} from "@/lib/api";
import { clamp } from "@/lib/format";
import { newId } from "@/lib/ids";
import { oilLevelFrom, providerLabel } from "@/lib/meal";
import { MAX_PHOTO_BYTES, prepareImage } from "@/lib/image";
import type {
  Job,
  KitchenwareItem,
  OilLevel,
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

const OIL_OPTIONS: { value: OilLevel; label: string; hint: string }[] = [
  { value: "light", label: "Home light", hint: "Less oil" },
  { value: "standard", label: "Standard", hint: "Usual" },
  { value: "rich", label: "Restaurant heavy", hint: "Rich" },
];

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
    label: "Reading photos",
    detail: "Looking at the plate, scale, and any label.",
  },
  {
    key: "matching",
    label: "Matching food",
    detail: "Checking your foods and the local nutrition database.",
  },
  {
    key: "calculating",
    label: "Calculating",
    detail: "Grams, oil delta, and honest ranges.",
  },
];

const ROLE_LABELS: Record<string, string> = {
  top_down: "Top-down",
  angle_45: "45°",
  scale: "Scale",
  label: "Label",
};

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
  const evidenceInputRef = useRef<HTMLInputElement>(null);
  const pendingRoleRef = useRef<PhotoRole>("angle_45");
  const oilTouchedRef = useRef(false);
  const previewUrls = useRef<Set<string>>(new Set());
  const idempotencyRef = useRef<{
    key: string;
    fingerprint: string;
    eatenAt: string;
  } | null>(null);

  const [mainPhoto, setMainPhoto] = useState<DraftPhoto | null>(null);
  const [evidence, setEvidence] = useState<DraftPhoto[]>([]);
  const [note, setNote] = useState("");
  const [oilLevel, setOilLevel] = useState<OilLevel>("standard");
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

  useEffect(() => {
    const urls = previewUrls.current;
    return () => {
      urls.forEach((url) => URL.revokeObjectURL(url));
      urls.clear();
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    Promise.allSettled([getKitchenware(), getProfile()]).then(
      ([kitchenResult, profileResult]) => {
        if (cancelled) return;
        if (kitchenResult.status === "fulfilled") {
          setKitchenware(kitchenResult.value);
        } else {
          const fetchError = kitchenResult.reason;
          if (!(fetchError instanceof ApiError && fetchError.status === 401)) {
            setKitchenwareError(
              "Kitchenware presets aren't available right now. You can still analyze the meal.",
            );
          }
        }
        if (
          profileResult.status === "fulfilled" &&
          !oilTouchedRef.current
        ) {
          setOilLevel(oilLevelFrom(profileResult.value.oil_default));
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
              "The analysis stopped before it could finish. Your draft is safe.",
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
        setJobNotice("Connection interrupted — retrying…");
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
      return "That photo is over 20 MB. Try a smaller photo or lower camera resolution.";
    }
    return null;
  };

  const onMainFile = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    const problem = validateFile(file);
    if (problem) {
      setFileError(problem);
      return;
    }
    setFileError("");
    if (mainPhoto) releasePreview(mainPhoto);
    setMainPhoto(trackPreview(file, "top_down"));
  };

  const onEvidenceFile = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    const role = pendingRoleRef.current;
    if (evidence.some((photo) => photo.role === role)) return;
    const problem = validateFile(file);
    if (problem) {
      setFileError(problem);
      return;
    }
    setFileError("");
    const draft = trackPreview(file, role);
    setEvidence((current) => [...current, draft]);
  };

  const removeMain = () => {
    if (!mainPhoto) return;
    releasePreview(mainPhoto);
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
      oilLevel,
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
          <p className="pageKicker">Step 2 of 2</p>
          <h1 className="pageTitle">
            {jobFailure ? "Analysis stopped" : "Analyzing your meal"}
          </h1>
          <p className="pageSubtitle">
            {jobFailure
              ? "Nothing was saved. Your photos and details are still in this draft."
              : "Keep this tab open. You can cancel and edit at any point."}
          </p>
        </header>

        {jobFailure ? (
          <section className={`card ${styles.failureCard}`} role="alert">
            <span className={styles.failureIcon} aria-hidden="true">
              <AlertIcon size={26} />
            </span>
            <h2>We couldn&apos;t finish this one</h2>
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
              A retry may create a new analysis attempt. Your original draft is kept
              locally until you leave this page.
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
                This usually takes 5–15 seconds. Analysis needs a connection and never
                runs in the background.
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
              The server may still finish the cancelled attempt, but nothing is saved to
              your log until you review and save it.
            </p>
          </>
        )}
      </div>
    );
  }

  return (
    <div className={`${styles.page} fadeIn`}>
      <header className={styles.header}>
        <p className="pageKicker">Step 1 of 2</p>
        <h1 className="pageTitle">Log a meal</h1>
        <p className="pageSubtitle">
          A top-down photo is the default. Add a 45° angle, a scale close-up, or a label
          only when it helps.
        </p>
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
                1 photo is enough. Evidence roles are not “more angles = better.”
              </p>
            </div>
            <span className="badge badgeNeutral">{allPhotos.length}/4</span>
          </div>

          <input
            ref={mainCameraRef}
            type="file"
            accept="image/*"
            capture="environment"
            className="srOnly"
            tabIndex={-1}
            onChange={onMainFile}
            aria-label="Take a top-down meal photo"
          />
          <input
            ref={mainGalleryRef}
            type="file"
            accept="image/*"
            className="srOnly"
            tabIndex={-1}
            onChange={onMainFile}
            aria-label="Choose a top-down meal photo"
          />

          {mainPhoto ? (
            <div className={styles.mainPreview}>
              <img src={mainPhoto.previewUrl} alt="Top-down meal preview" />
              <span className={styles.previewBadge}>Top-down</span>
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
              <p className={styles.captureTitle}>Start with the whole plate</p>
              <p className="helpText">
                Shoot from above with the plate fully in frame. Avoid glare and heavy
                shadows.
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
                  Gallery
                </button>
              </div>
            </div>
          )}

          <div className={styles.evidenceBlock}>
            <div className={styles.evidenceHead}>
              <div>
                <h3 className={styles.evidenceTitle}>Optional evidence</h3>
                <p className="helpText">Use only what you actually have.</p>
              </div>
            </div>

            <input
              ref={evidenceInputRef}
              type="file"
              accept="image/*"
              capture="environment"
              className="srOnly"
              tabIndex={-1}
              onChange={onEvidenceFile}
              aria-label="Take an evidence photo"
            />

            <div className={styles.evidenceAddRow}>
              <button
                type="button"
                className="chip"
                disabled={evidence.some((photo) => photo.role === "angle_45")}
                onClick={() => {
                  pendingRoleRef.current = "angle_45";
                  evidenceInputRef.current?.click();
                }}
              >
                <CameraIcon size={15} />
                45° angle
              </button>
              <button
                type="button"
                className="chip"
                disabled={evidence.some((photo) => photo.role === "scale")}
                onClick={() => {
                  pendingRoleRef.current = "scale";
                  evidenceInputRef.current?.click();
                }}
              >
                <ScaleIcon size={15} />
                Scale LCD
              </button>
              <button
                type="button"
                className="chip"
                disabled={evidence.some((photo) => photo.role === "label")}
                onClick={() => {
                  pendingRoleRef.current = "label";
                  evidenceInputRef.current?.click();
                }}
              >
                <TagIcon size={15} />
                Nutrition label
              </button>
            </div>

            {evidence.length > 0 ? (
              <ul className={styles.evidenceList}>
                {evidence.map((photo) => (
                  <li key={photo.key} className={styles.evidenceItem}>
                    <img src={photo.previewUrl} alt="" width={54} height={54} />
                    <span className={styles.evidenceMeta}>
                      <span className={styles.evidenceRole}>
                        {ROLE_LABELS[photo.role] ?? photo.role}
                      </span>
                      <span className="tiny muted">{photo.file.name}</span>
                    </span>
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
          </div>
        </section>

        <section className={`card cardPad ${styles.detailsCard}`} aria-labelledby="details-heading">
          <h2 id="details-heading" className={styles.sectionTitle}>
            What&apos;s on the plate?
          </h2>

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
              placeholder="Maa's dal, 1 katori; 2 rotis; less oil"
              rows={3}
            />
            <div className="spread">
              <p className="helpText">
                Portions, brand, or how it was cooked all help matching.
              </p>
              <span className="tiny muted">{note.length}/500</span>
            </div>
          </div>

          <fieldset className={styles.fieldset}>
            <legend className={styles.legend}>Oil or ghee level</legend>
            <div className="segmented" role="radiogroup" aria-label="Oil level">
              {OIL_OPTIONS.map((option) => (
                <button
                  key={option.value}
                  type="button"
                  role="radio"
                  aria-checked={oilLevel === option.value}
                  className="segment"
                  onClick={() => {
                    oilTouchedRef.current = true;
                    setOilLevel(option.value);
                  }}
                >
                  {option.label}
                  <small>{option.hint}</small>
                </button>
              ))}
            </div>
            <p className="helpText">
              Oil is added as a dish-level delta, never double-counted. It is the biggest
              hidden source of error.
            </p>
          </fieldset>

          <fieldset className={styles.fieldset}>
            <legend className={styles.legend}>Scale mode</legend>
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
                ? "We'll use a scale reading if one is visible; otherwise kitchenware presets."
                : scaleMode === "manual"
                  ? "Type the weights you measured. The scale stays optional."
                  : scaleMode === "cumulative"
                    ? "Readings are totals after each item is added; deltas are calculated."
                    : scaleMode === "direct"
                      ? "Each reading is the weight of that item on its own."
                      : "No scale — use katori, bowl, plate, and roti presets."}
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
            <legend className={styles.legend}>Kitchenware anchors</legend>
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
                      {item.volume_ml ? ` · ${item.volume_ml} ml` : ""}
                    </button>
                  ))}
                </div>
                <p className="helpText">
                  Select only the vessels in this photo. Fill fractions are editable in
                  Settings.
                </p>
              </>
            ) : (
              <p className="helpText">
                {kitchenwareError ||
                  "No kitchenware presets yet. The analysis will fall back to visual portions."}
              </p>
            )}
          </fieldset>
        </section>

        {allPhotos.length === 0 ? (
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

        <div className={styles.submitBlock}>
          {uploadStage ? (
            <div className="stack" role="status" style={{ gap: 7 }}>
              <div className="notice">
                <SparklesIcon size={18} />
                <span>
                  {uploadStage === "preparing"
                    ? `Preparing ${allPhotos.length} photo${allPhotos.length === 1 ? "" : "s"} for upload…`
                    : "Uploading to your server…"}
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
              : "Analyze meal"}
          </button>
          <p className={styles.submitNote}>
            Photos are re-encoded to a 1024–1280 px long edge and stripped of GPS before
            upload. Nothing is saved to your log until you review it.
          </p>
          <p className={styles.submitNote}>
            <Link href="/privacy">How photos are processed</Link>
          </p>
        </div>
      </form>
    </div>
  );
}
