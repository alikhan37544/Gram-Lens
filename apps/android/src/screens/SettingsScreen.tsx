import { useState } from 'react'
import { Text, TextInput, View } from 'nitro-ui-renderer'
import type { StackNavigationProp } from 'nitro-ui-navigation'
import { GramLensNative } from 'app-gramlensnative'
import { ApiError, deleteAccount, exportData } from '../api/client'
import { useApp } from '../state/AppContext'
import {
  Button,
  Card,
  Chip,
  Disclaimer,
  Field,
  Header,
  Notice,
  Page,
  Pressable,
  SectionTitle,
} from '../components/ui'
import { colors, radius } from '../theme'
import type { RootStackParamList } from '../navigation'

type Navigation = StackNavigationProp<RootStackParamList, 'Main'>

const native = new GramLensNative()

function Toggle({ value, onChange }: { value: boolean; onChange: (next: boolean) => void }) {
  return (
    <Pressable
      onPress={() => onChange(!value)}
      layout={{ width: 52, height: 32, padding: 3 }}
      style={{ background: value ? colors.brand : colors.surface3, cornerRadius: 999 }}
    >
      <View
        layout={{
          width: 26,
          height: 26,
          alignSelf: value ? 'flex-end' : 'flex-start',
        }}
        style={{ background: colors.surface, cornerRadius: 999 }}
      />
    </Pressable>
  )
}

function todayStamp(): string {
  const now = new Date()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${now.getFullYear()}-${month}-${day}`
}

export function SettingsScreen({ navigation }: { navigation: Navigation }) {
  const {
    user,
    profile,
    baseUrl,
    hideCalories,
    updateProfile,
    signOutNow,
    changeBaseUrl,
  } = useApp()
  const [kcal, setKcal] = useState(String(profile?.goals?.kcal ?? profile?.goals?.energy_kcal ?? ''))
  const [protein, setProtein] = useState(String(profile?.goals?.protein_g ?? ''))
  const [units, setUnits] = useState(profile?.units === 'imperial' ? 'imperial' : 'metric')
  const [goalNote, setGoalNote] = useState('')
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [serverDraft, setServerDraft] = useState(baseUrl)
  const [serverNote, setServerNote] = useState('')
  const [exportNote, setExportNote] = useState('')

  async function saveGoals() {
    setBusy('goals')
    setError('')
    setGoalNote('')
    try {
      const parsedKcal = Number.parseInt(kcal, 10)
      const parsedProtein = Number.parseInt(protein, 10)
      if (!Number.isFinite(parsedKcal) || parsedKcal < 800 || parsedKcal > 6000) {
        setGoalNote('Enter a daily energy goal between 800 and 6000 kcal, or leave it blank.')
        return
      }
      if (!Number.isFinite(parsedProtein) || parsedProtein < 10 || parsedProtein > 400) {
        setGoalNote('Enter a protein goal between 10 and 400 g.')
        return
      }
      await updateProfile({
        goals: { kcal: parsedKcal, protein_g: parsedProtein },
        units: units as 'metric' | 'imperial',
      })
      setGoalNote('Goals saved.')
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Could not save goals.')
    } finally {
      setBusy('')
    }
  }

  async function toggleHideCalories(next: boolean) {
    setBusy('hide')
    setError('')
    try {
      await updateProfile({ hide_calories: next })
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Could not update the setting.')
    } finally {
      setBusy('')
    }
  }

  async function saveServer() {
    setBusy('server')
    setServerNote('')
    try {
      const saved = await changeBaseUrl(serverDraft)
      setServerDraft(saved)
      setServerNote('Server saved. Sign in again on this server.')
    } catch (caught) {
      setServerNote(caught instanceof Error ? caught.message : 'Could not switch servers.')
    } finally {
      setBusy('')
    }
  }

  async function doExport() {
    setBusy('export')
    setError('')
    setExportNote('')
    try {
      const payload = await exportData()
      const text = JSON.stringify(payload, null, 2)
      const name = await native.saveToDownloads(
        `gramlens-export-${todayStamp()}.json`,
        'application/json',
        text,
      )
      setExportNote(`Export saved to Downloads/GramLens/${name}`)
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : caught instanceof Error
            ? caught.message
            : 'Export failed.',
      )
    } finally {
      setBusy('')
    }
  }

  async function removeAccount() {
    setError('')
    const password = await native.promptPassword(
      'Delete account and data',
      'This removes meals, items, corrections, personal foods, kitchenware, and photos. Enter your app password to continue.',
    )
    if (!password) return
    const confirmed = await native.confirm(
      'Delete everything?',
      'This cannot be undone. Export first if you want a copy.',
      'Delete account',
    )
    if (!confirmed) return
    setBusy('delete')
    try {
      await deleteAccount(password)
      await signOutNow()
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : 'Could not delete the account. Check the password and try again.',
      )
    } finally {
      setBusy('')
    }
  }

  return (
    <Page>
      <Header
        kicker="Settings"
        title="Your GramLens"
        subtitle={user?.email ? `Signed in as ${user.email}` : 'Personal, single-user deployment.'}
      />

      {error ? (
        <View layout={{ marginBottom: 12 }}>
          <Notice tone="danger">{error}</Notice>
        </View>
      ) : null}

      <SectionTitle>Daily goals</SectionTitle>
      <Card layout={{ gap: 12 }}>
        <Field label="Energy goal (kcal)" help="Used only for the Today summary. No deficit gamification.">
          <TextInput
            key={`kcal-${profile?.updated_at ?? 'none'}`}
            defaultValue={kcal}
            placeholder="2000"
            onTextChanged={(change) => setKcal(change.text)}
            layout={{ height: 50, paddingHorizontal: 14, borderWidth: 1 }}
            style={{ background: colors.surface, borderColor: colors.lineStrong, cornerRadius: 14 }}
          />
        </Field>
        <Field label="Protein goal (g)">
          <TextInput
            key={`protein-${profile?.updated_at ?? 'none'}`}
            defaultValue={protein}
            placeholder="100"
            onTextChanged={(change) => setProtein(change.text)}
            layout={{ height: 50, paddingHorizontal: 14, borderWidth: 1 }}
            style={{ background: colors.surface, borderColor: colors.lineStrong, cornerRadius: 14 }}
          />
        </Field>
        <View layout={{ gap: 6 }}>
          <Text fontSize={13} fontWeight="bold" color={colors.inkSoft}>
            Units
          </Text>
          <View layout={{ flexDirection: 'row', gap: 8 }}>
            <Chip label="Metric (g)" selected={units === 'metric'} onPress={() => setUnits('metric')} />
            <Chip label="Imperial (oz)" selected={units === 'imperial'} onPress={() => setUnits('imperial')} />
          </View>
        </View>
        <Button
          label={busy === 'goals' ? 'Saving…' : 'Save goals'}
          compact
          disabled={busy === 'goals'}
          onPress={saveGoals}
        />
        {goalNote ? (
          <Text fontSize={12} color={colors.muted}>
            {goalNote}
          </Text>
        ) : null}
      </Card>

      <SectionTitle>Comfort</SectionTitle>
      <Card layout={{ gap: 12 }}>
        <View
          layout={{
            flexDirection: 'row',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 14,
          }}
        >
          <View layout={{ flex: 1, gap: 2 }}>
            <Text fontSize={15} fontWeight="bold" color={colors.ink}>
              Hide calorie numbers
            </Text>
            <Text fontSize={12} color={colors.muted} lineHeight={17}>
              Hides kcal on Today, meal cards, and review. Items and macros stay available.
            </Text>
          </View>
          <Toggle value={hideCalories} onChange={toggleHideCalories} />
        </View>
        <View
          layout={{ borderWidth: 1, padding: 11 }}
          style={{ background: colors.accentSoft, borderColor: colors.accent, cornerRadius: 12 }}
        >
          <Text fontSize={12} color={colors.accentText} lineHeight={18}>
            If tracking becomes stressful, pause it. GramLens is a logging aid, not a weight-loss
            coach. Tele-MANAS in India: 14416.
          </Text>
        </View>
      </Card>

      <SectionTitle>Server</SectionTitle>
      <Card layout={{ gap: 10 }}>
        <Field
          label="API base URL"
          help="Hosted default https://gramlens.fly.dev/api. Local emulator: http://10.0.2.2:8000/api. Release builds need HTTPS. Must end in /api; the app checks /api/health before saving. Changing servers signs this app out."
        >
          <TextInput
            defaultValue={serverDraft}
            onTextChanged={(change) => setServerDraft(change.text)}
            layout={{ height: 50, paddingHorizontal: 14, borderWidth: 1 }}
            style={{ background: colors.surface, borderColor: colors.lineStrong, cornerRadius: 14 }}
          />
        </Field>
        <Button
          label={busy === 'server' ? 'Saving…' : 'Save server'}
          variant="secondary"
          compact
          disabled={busy === 'server'}
          onPress={saveServer}
        />
        {serverNote ? (
          <Text fontSize={12} color={colors.muted}>
            {serverNote}
          </Text>
        ) : null}
        <Text fontSize={11} color={colors.muted} lineHeight={17}>
          The app never holds provider keys. Analysis runs on your server; this client only talks to
          the GramLens API.
        </Text>
      </Card>

      <SectionTitle>Your data</SectionTitle>
      <Card layout={{ gap: 12 }}>
        <Text fontSize={12} color={colors.inkSoft} lineHeight={18}>
          Export profile, kitchenware, meals, items, corrections, and personal foods as JSON. Photos
          are available from the PWA export.
        </Text>
        <Button
          label={busy === 'export' ? 'Preparing export…' : 'Export to Downloads'}
          variant="secondary"
          compact
          disabled={busy === 'export'}
          onPress={doExport}
        />
        {exportNote ? (
          <Notice tone="success">{exportNote}</Notice>
        ) : null}
        <View layout={{ paddingTop: 12 }}>
          <View layout={{ height: 1, marginBottom: 10 }} style={{ background: colors.line }} />
          <Text fontSize={12} fontWeight="bold" color={colors.danger}>
            Delete account and data
          </Text>
          <Text fontSize={12} color={colors.muted} lineHeight={18} layout={{ marginTop: 3 }}>
            Removes this user's meals and photos. Requires your app password and a second
            confirmation.
          </Text>
        </View>
        <Button
          label={busy === 'delete' ? 'Deleting…' : 'Delete everything'}
          variant="danger"
          compact
          disabled={busy === 'delete'}
          onPress={removeAccount}
        />
      </Card>

      <SectionTitle>Privacy and terms</SectionTitle>
      <Card layout={{ gap: 8 }}>
        <Pressable onPress={() => navigation.navigate('Legal', { kind: 'privacy' })} layout={{ minHeight: 48, justifyContent: 'center' }}>
          <Text fontSize={14} fontWeight="bold" color={colors.brand}>
            Privacy notice
          </Text>
        </Pressable>
        <View layout={{ height: 1 }} style={{ background: colors.line }} />
        <Pressable onPress={() => navigation.navigate('Legal', { kind: 'terms' })} layout={{ minHeight: 48, justifyContent: 'center' }}>
          <Text fontSize={14} fontWeight="bold" color={colors.brand}>
            Terms of use
          </Text>
        </Pressable>
        <View layout={{ height: 1 }} style={{ background: colors.line }} />
        <Text fontSize={11} color={colors.muted} lineHeight={17}>
          Session cookies are kept in app-private, unencrypted storage (NitroUI has no cookie jar).
          Use a device lock and avoid shared or rooted devices.
        </Text>
      </Card>

      <View layout={{ marginTop: 20 }}>
        <Button label="Sign out" variant="ghost" onPress={() => void signOutNow()} />
      </View>

      <Disclaimer />
    </Page>
  )
}
