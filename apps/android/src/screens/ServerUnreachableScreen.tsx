import { useState } from 'react'
import {
  ScrollView,
  ScrollViewContent,
  Text,
  TextInput,
  useSafeAreaInsets,
  View,
} from 'nitro-ui-renderer'
import { Button, Card, Disclaimer, Field, Notice } from '../components/ui'
import { useApp } from '../state/AppContext'
import { colors, radius } from '../theme'

/**
 * Shown when the saved session could not be checked because the server was
 * unreachable (network error, 5xx, restart). The session is kept, so Retry
 * restores the app without re-entering the password.
 */
export function ServerUnreachableScreen() {
  const { baseUrl, bootError, retryBoot, changeBaseUrl } = useApp()
  const insets = useSafeAreaInsets()
  const [serverDraft, setServerDraft] = useState(baseUrl)
  const [busy, setBusy] = useState('')
  const [note, setNote] = useState('')

  async function retry() {
    setBusy('retry')
    setNote('')
    try {
      await retryBoot()
    } finally {
      setBusy('')
    }
  }

  async function saveServer() {
    setBusy('server')
    setNote('')
    try {
      await changeBaseUrl(serverDraft)
      setNote('Server updated.')
    } catch (caught) {
      setNote(caught instanceof Error ? caught.message : 'Could not switch servers.')
    } finally {
      setBusy('')
    }
  }

  return (
    <View layout={{ flex: 1 }} style={{ background: colors.bg }}>
      <ScrollView layout={{ flex: 1 }} showsVerticalScrollIndicator={false}>
        <ScrollViewContent
          layout={{
            paddingTop: insets.top + 30,
            paddingLeft: insets.left + 18,
            paddingRight: insets.right + 18,
            paddingBottom: insets.bottom + 28,
            gap: 18,
          }}
        >
          <View layout={{ gap: 6 }}>
            <Text fontSize={11} fontWeight="bold" color={colors.muted}>
              CONNECTION
            </Text>
            <Text fontSize={34} fontWeight="bold" color={colors.ink} lineHeight={38}>
              Can't reach your server
            </Text>
            <Text fontSize={14} color={colors.muted} lineHeight={20}>
              Your session is saved on this device. Check the server or your connection, then retry.
            </Text>
          </View>

          {bootError ? <Notice tone="danger">{bootError}</Notice> : null}

          <Button
            label={busy === 'retry' ? 'Retrying…' : 'Retry'}
            onPress={retry}
            disabled={Boolean(busy)}
          />

          <Card layout={{ gap: 10 }}>
            <Field
              label="Server address"
              help="Must end in /api. The app checks /api/health before saving."
            >
              <TextInput
                defaultValue={serverDraft}
                placeholder="https://gramlens.fly.dev/api"
                onTextChanged={(change) => setServerDraft(change.text)}
                layout={{ height: 50, paddingHorizontal: 14, borderWidth: 1 }}
                style={{
                  background: colors.surface,
                  borderColor: colors.lineStrong,
                  cornerRadius: 14,
                }}
              />
            </Field>
            <Button
              label={busy === 'server' ? 'Checking…' : 'Use this server'}
              variant="secondary"
              compact
              disabled={Boolean(busy)}
              onPress={saveServer}
            />
            {note ? (
              <Text fontSize={12} color={colors.muted}>
                {note}
              </Text>
            ) : null}
            <View
              layout={{ borderWidth: 1, padding: 11 }}
              style={{ background: colors.accentSoft, borderColor: colors.accent, cornerRadius: radius.md }}
            >
              <Text fontSize={12} color={colors.accentText} lineHeight={18}>
                An unreachable server is not a reason to sign out. Signing out is still available from
                Settings once the app reconnects.
              </Text>
            </View>
          </Card>

          <Disclaimer />
        </ScrollViewContent>
      </ScrollView>
    </View>
  )
}
