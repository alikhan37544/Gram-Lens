import { useEffect, useRef, useState } from 'react'
import { Text, View } from 'nitro-ui-renderer'
import type { StackNavigationProp } from 'nitro-ui-navigation'
import { ApiError, getJob } from '../api/client'
import type { Job } from '../api/types'
import { Button, Card, Disclaimer, Header, Notice, Page, ProgressBar } from '../components/ui'
import { colors, radius } from '../theme'
import type { RootStackParamList } from '../navigation'

type Navigation = StackNavigationProp<RootStackParamList, 'Processing'>

const stageCopy: Record<string, { title: string; detail: string; progress: number }> = {
  uploaded: {
    title: 'Uploading your photos',
    detail: 'Photos stay on your GramLens server.',
    progress: 0.15,
  },
  perceiving: {
    title: 'Reading your photos',
    detail: 'Finding dishes, portions, and kitchenware anchors.',
    progress: 0.4,
  },
  grounding: {
    title: 'Matching Indian dishes',
    detail: 'Personal cache, recipes, then the local nutrition table.',
    progress: 0.7,
  },
  calculating: {
    title: 'Calculating ranges',
    detail: 'Grams, macros, and the oil delta.',
    progress: 0.9,
  },
  done: { title: 'Ready for review', detail: 'Check the uncertain items first.', progress: 1 },
}

export function ProcessingScreen({
  navigation,
  route,
}: {
  navigation: Navigation
  route: { params: RootStackParamList['Processing'] }
}) {
  const { jobId, mealId } = route.params
  const [job, setJob] = useState<Job | null>(null)
  const [error, setError] = useState('')
  const navigated = useRef(false)

  useEffect(() => {
    let cancelled = false
    let timer: ReturnType<typeof setTimeout> | null = null

    async function poll() {
      try {
        const next = await getJob(jobId)
        if (cancelled) return
        setJob(next)
        setError('')
        if (next.status === 'done') {
          if (!navigated.current) {
            navigated.current = true
            navigation.replace('Review', { mealId })
          }
          return
        }
        if (next.status === 'failed') return
        timer = setTimeout(poll, 1000)
      } catch (caught) {
        if (cancelled) return
        setError(
          caught instanceof ApiError && caught.status === 401
            ? 'Your session expired. Sign in again.'
            : 'Lost contact with the job. Retrying…',
        )
        timer = setTimeout(poll, 2000)
      }
    }

    void poll()
    return () => {
      cancelled = true
      if (timer) clearTimeout(timer)
    }
  }, [jobId, mealId, navigation])

  const stage = stageCopy[job?.stage ?? 'uploaded'] ?? stageCopy.uploaded
  const progress = typeof job?.progress === 'number' && job.progress > 0 ? job.progress : stage.progress
  const failed = job?.status === 'failed'

  return (
    <Page bottomPadding={40}>
      <Header
        kicker="Analyzing"
        title={failed ? 'Analysis stopped' : stage.title}
        subtitle={failed ? 'Your photos and note are safe. Retry or open the draft.' : stage.detail}
      />

      <Card layout={{ gap: 14 }} tone="tint">
        <View layout={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }}>
          <Text fontSize={12} fontWeight="bold" color={colors.brandStrong}>
            {failed ? 'FAILED' : 'IN PROGRESS'}
          </Text>
          <Text fontSize={12} color={colors.inkSoft}>
            {`${Math.round(progress * 100)}%`}
          </Text>
        </View>
        <ProgressBar progress={failed ? 1 : progress} tone={failed ? 'accent' : 'brand'} />
        <Text fontSize={13} color={colors.inkSoft} lineHeight={19}>
          {failed ? 'You can retry with the same photo or open the partial draft.' : job?.message || 'This usually takes 10–30 seconds.'}
        </Text>
        {job?.provider ? (
          <Text fontSize={11} color={colors.muted}>
            Provider: {job.provider}
            {job.attempt && job.attempt > 1 ? ` · attempt ${job.attempt}` : ''}
          </Text>
        ) : null}
      </Card>

      {error ? (
        <View layout={{ marginTop: 12 }}>
          <Notice tone="warning">{error}</Notice>
        </View>
      ) : null}

      {failed ? (
        <View layout={{ marginTop: 12 }}>
          <Notice tone="danger">
            {job?.error?.message || 'The analysis could not finish. Your upload is preserved.'}
          </Notice>
        </View>
      ) : null}

      <View
        layout={{
          marginTop: 18,
          borderWidth: 1,
          padding: 14,
          gap: 4,
        }}
        style={{ background: colors.surface2, borderColor: colors.line, cornerRadius: radius.md }}
      >
        <Text fontSize={12} fontWeight="bold" color={colors.inkSoft}>
          You can leave this screen
        </Text>
        <Text fontSize={12} color={colors.muted} lineHeight={18}>
          Analysis continues on the server. Today will show the meal when you refresh.
        </Text>
      </View>

      <View layout={{ marginTop: 18, gap: 10 }}>
        {failed ? (
          <>
            <Button label="Open draft" onPress={() => navigation.replace('Review', { mealId })} />
            <Button label="Back to capture" variant="secondary" onPress={() => navigation.goBack()} />
          </>
        ) : (
          <Button label="Continue in background" variant="secondary" onPress={() => navigation.goBack()} />
        )}
      </View>

      <Disclaimer />
    </Page>
  )
}
