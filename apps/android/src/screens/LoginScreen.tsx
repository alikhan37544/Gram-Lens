import { useState } from 'react'
import {
  Image,
  ScrollView,
  ScrollViewContent,
  Text,
  TextInput,
  useSafeAreaInsets,
  View,
} from 'nitro-ui-renderer'
import { GramLensNative } from 'app-gramlensnative'
import { ApiError } from '../api/client'
import { useApp } from '../state/AppContext'
import { Button, Card, Field, Notice, Pressable } from '../components/ui'
import { colors, radius } from '../theme'
import leaf from '../assets/icons/leaf.svg'

const native = new GramLensNative()

export function LoginScreen() {
  const { authenticate, baseUrl, changeBaseUrl } = useApp()
  const insets = useSafeAreaInsets()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [showServer, setShowServer] = useState(false)
  const [serverDraft, setServerDraft] = useState(baseUrl)
  const [serverNote, setServerNote] = useState('')

  async function promptSignIn() {
    setError('')
    const password = await native.promptPassword(
      'Sign in to GramLens',
      'Enter the app password you configured on the server.',
    )
    if (!password) return
    setBusy(true)
    try {
      await authenticate(password)
    } catch (caught) {
      if (caught instanceof ApiError) {
        setError(caught.message)
      } else {
        setError('Sign in failed. Check the password and server URL.')
      }
    } finally {
      setBusy(false)
    }
  }

  async function saveServer() {
    setServerNote('')
    setBusy(true)
    try {
      const saved = await changeBaseUrl(serverDraft)
      setServerDraft(saved)
      setServerNote('Server updated.')
      setShowServer(false)
    } catch (caught) {
      setServerNote(caught instanceof Error ? caught.message : 'Could not switch servers.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <View layout={{ flex: 1 }} style={{ background: colors.bg }}>
      <ScrollView layout={{ flex: 1 }} showsVerticalScrollIndicator={false}>
        <ScrollViewContent
          layout={{
            paddingTop: insets.top + 40,
            paddingLeft: insets.left + 22,
            paddingRight: insets.right + 22,
            paddingBottom: insets.bottom + 28,
            gap: 18,
          }}
        >
          <View layout={{ alignItems: 'center', gap: 10 }}>
            <View
              layout={{ width: 72, height: 72, alignItems: 'center', justifyContent: 'center' }}
              style={{ background: colors.brand, cornerRadius: 24 }}
            >
              <Image image={leaf} resizeMode="contain" layout={{ width: 38, height: 38 }} style={{ tintColor: colors.brandInk }} />
            </View>
            <Text fontSize={36} fontWeight="bold" color={colors.ink} textAlign="center">
              GramLens
            </Text>
            <Text fontSize={14} color={colors.muted} textAlign="center" lineHeight={21}>
              Grounded estimates for home-cooked Indian meals. Photos in, honest ranges out.
            </Text>
          </View>

          <Card layout={{ gap: 14 }}>
            <Text fontSize={22} fontWeight="bold" color={colors.ink}>
              Welcome back
            </Text>
            <Text fontSize={14} color={colors.inkSoft} lineHeight={20}>
              This is a personal server. Sign in with the app password; the session stays on this
              device.
            </Text>
            {error ? <Notice tone="danger">{error}</Notice> : null}
            <Button
              label={busy ? 'Signing in…' : 'Sign in'}
              onPress={promptSignIn}
              disabled={busy}
            />
            <View layout={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }}>
              <Text fontSize={12} color={colors.muted} numberOfLines={1} layout={{ flexShrink: 1 }}>
                {baseUrl}
              </Text>
              <View
                layout={{ paddingVertical: 6, paddingHorizontal: 8 }}
                style={{ background: colors.surface2, cornerRadius: 8 }}
              >
                <Pressable onPress={() => setShowServer((open) => !open)}>
                  <Text fontSize={12} fontWeight="bold" color={colors.brand}>
                    {showServer ? 'Close' : 'Change server'}
                  </Text>
                </Pressable>
              </View>
            </View>
            {showServer ? (
              <View layout={{ gap: 10 }}>
                <Field
                  label="API base URL"
                  help="Android emulator: http://10.0.2.2:8000/api. Physical device: the computer's LAN IP, for example http://192.168.1.20:8000/api. Must end in /api; the app checks /api/health before saving."
                >
                  <TextInput
                    defaultValue={serverDraft}
                    placeholder="http://10.0.2.2:8000/api"
                    onTextChanged={(change) => setServerDraft(change.text)}
                    layout={{ height: 52, paddingHorizontal: 14, borderWidth: 1 }}
                    style={{
                      background: colors.surface,
                      borderColor: colors.lineStrong,
                      cornerRadius: 14,
                    }}
                  />
                </Field>
                <Button label="Use this server" variant="secondary" compact onPress={saveServer} disabled={busy} />
                {serverNote ? <Text fontSize={12} color={colors.muted}>{serverNote}</Text> : null}
              </View>
            ) : null}
          </Card>

          <View
            layout={{ borderWidth: 1, padding: 14, gap: 6 }}
            style={{ background: colors.accentSoft, borderColor: colors.accent, cornerRadius: radius.md }}
          >
            <Text fontSize={12} fontWeight="bold" color={colors.accentText}>
              Local-first, private by default
            </Text>
            <Text fontSize={12} color={colors.inkSoft} lineHeight={18}>
              Photos are sent only to your GramLens server for analysis. No analytics, no third-party
              provider calls from this app.
            </Text>
          </View>

          <Text fontSize={11} color={colors.muted} textAlign="center" lineHeight={17}>
            Estimates are approximate and not medical advice. Always check ingredients and allergens
            yourself.
          </Text>
        </ScrollViewContent>
      </ScrollView>
    </View>
  )
}
