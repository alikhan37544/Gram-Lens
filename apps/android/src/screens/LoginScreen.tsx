import { useEffect, useState } from 'react'
import {
  Image,
  ScrollView,
  ScrollViewContent,
  Text,
  TextInput,
  useSafeAreaInsets,
  View,
} from 'nitro-ui-renderer'
import { Linking } from 'nitro-ui-core'
import { GramLensNative } from 'app-gramlensnative'
import {
  ApiError,
  getAuthConfig,
  pollDeviceLink,
  startDeviceLink,
} from '../api/client'
import type { AuthConfig, DeviceStart } from '../api/types'
import { useApp } from '../state/AppContext'
import { Button, Card, Field, Notice, Pressable } from '../components/ui'
import { colors, radius } from '../theme'
import leaf from '../assets/icons/leaf.svg'

const native = new GramLensNative()

export function LoginScreen() {
  const { authenticate, completeDeviceSignIn, baseUrl, changeBaseUrl } = useApp()
  const insets = useSafeAreaInsets()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [showServer, setShowServer] = useState(false)
  const [serverDraft, setServerDraft] = useState(baseUrl)
  const [serverNote, setServerNote] = useState('')
  const [authConfig, setAuthConfig] = useState<AuthConfig | null>(null)
  const [device, setDevice] = useState<DeviceStart | null>(null)
  const [deviceError, setDeviceError] = useState('')

  useEffect(() => {
    let cancelled = false
    getAuthConfig()
      .then((config) => {
        if (!cancelled) setAuthConfig(config)
      })
      .catch(() => {
        // The password path still works if the config cannot be read.
      })
    return () => {
      cancelled = true
    }
  }, [])

  // Poll only while a code is outstanding. Single-flight: the next tick is
  // scheduled after the previous response, so a slow network cannot stack
  // requests.
  useEffect(() => {
    if (!device) return
    const deviceCode = device.device_code
    let cancelled = false
    let timer: ReturnType<typeof setTimeout> | null = null

    async function tick() {
      if (cancelled) return
      try {
        const result = await pollDeviceLink(deviceCode)
        if (cancelled) return
        if (result.status === 'approved' && result.session_token && result.csrf_token) {
          setDevice(null)
          await completeDeviceSignIn(result.session_token, result.csrf_token)
          return
        }
        if (result.status === 'expired') {
          setDevice(null)
          setDeviceError('That code expired. Start again to get a fresh one.')
          return
        }
        timer = setTimeout(tick, 2000)
      } catch (caught) {
        if (cancelled) return
        if (caught instanceof ApiError && caught.status === 403) {
          setDevice(null)
          setDeviceError(caught.message)
          return
        }
        // Transient network trouble: keep trying until the code expires.
        timer = setTimeout(tick, 3000)
      }
    }

    timer = setTimeout(tick, 1500)
    return () => {
      cancelled = true
      if (timer) clearTimeout(timer)
    }
  }, [device, completeDeviceSignIn])

  async function startGoogle() {
    setError('')
    setDeviceError('')
    try {
      const started = await startDeviceLink()
      setDevice(started)
      await Linking.openURL(started.verification_url)
    } catch (caught) {
      setDevice(null)
      setDeviceError(
        caught instanceof ApiError
          ? caught.message
          : 'Could not open the browser. Check the server URL and try again.',
      )
    }
  }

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
              Simple calorie estimates for home-cooked Indian meals.
            </Text>
          </View>

          <Card layout={{ gap: 14 }}>
            <Text fontSize={22} fontWeight="bold" color={colors.ink}>
              Welcome back
            </Text>
            <Text fontSize={14} color={colors.inkSoft} lineHeight={20}>
              Sign-in stays on this device. With Google, you approve a short code in the browser
              once; the app picks the session up by itself.
            </Text>

            {authConfig?.google_enabled ? (
              device ? (
                <View layout={{ gap: 10 }}>
                  <Text fontSize={12} fontWeight="bold" color={colors.inkSoft}>
                    Code to approve in the browser
                  </Text>
                  <Text fontSize={30} fontWeight="bold" color={colors.brandStrong}>
                    {device.user_code}
                  </Text>
                  <Text fontSize={12} color={colors.muted} lineHeight={18}>
                    Approve this code on the page that opened, then come back here. This screen
                    finishes by itself. The code expires in 10 minutes and works once.
                  </Text>
                  <Button
                    label="Open the browser again"
                    variant="secondary"
                    compact
                    onPress={() => void Linking.openURL(device.verification_url)}
                  />
                  <Button label="Cancel" variant="ghost" compact onPress={() => setDevice(null)} />
                </View>
              ) : (
                <Button
                  label="Continue with Google"
                  onPress={() => void startGoogle()}
                  disabled={busy}
                />
              )
            ) : null}

            {deviceError ? <Notice tone="danger">{deviceError}</Notice> : null}
            {error ? <Notice tone="danger">{error}</Notice> : null}

            {authConfig?.password_enabled !== false ? (
              <Button
                label={busy ? 'Signing in…' : 'Use owner password'}
                variant={authConfig?.google_enabled ? 'secondary' : 'primary'}
                onPress={promptSignIn}
                disabled={busy || Boolean(device)}
              />
            ) : null}<View layout={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }}>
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
                  help="Hosted default https://gramlens.fly.dev/api. Local emulator: http://10.0.2.2:8000/api. Release builds need HTTPS. Must end in /api; the app checks /api/health before saving."
                >
                  <TextInput
                    defaultValue={serverDraft}
                    placeholder="https://gramlens.fly.dev/api"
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
