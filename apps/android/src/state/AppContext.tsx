import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import {
  clearSessionCookies,
  cookieHeader,
  fetchMe,
  getProfile,
  patchProfile,
  signIn,
  signOut,
} from '../api/client'
import type { Profile, ProfilePatch, User } from '../api/types'
import {
  getApiBase,
  readBool,
  setApiBase,
  writeBool,
} from '../lib/storage'
import type { MainTab } from '../components/BottomNav'

type AuthStatus = 'loading' | 'anonymous' | 'authenticated'

type AppContextValue = {
  status: AuthStatus
  user: User | null
  profile: Profile | null
  hideCalories: boolean
  baseUrl: string
  mainTab: MainTab
  dataVersion: number
  authenticate: (password: string) => Promise<void>
  signOutNow: () => Promise<void>
  reloadProfile: () => Promise<void>
  updateProfile: (patch: ProfilePatch) => Promise<void>
  setMainTab: (tab: MainTab) => void
  bumpData: () => void
  changeBaseUrl: (value: string) => Promise<void>
}

const AppContext = createContext<AppContextValue | null>(null)

export function AppProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>('loading')
  const [user, setUser] = useState<User | null>(null)
  const [profile, setProfile] = useState<Profile | null>(null)
  const [hideCalories, setHideCalories] = useState<boolean>(readBool('hide_calories', false))
  const [baseUrl, setBaseUrl] = useState<string>(getApiBase())
  const [mainTab, setMainTab] = useState<MainTab>('today')
  const [dataVersion, setDataVersion] = useState(0)

  const loadProfile = useCallback(async () => {
    try {
      const next = await getProfile()
      setProfile(next)
      const hidden = Boolean(next.hide_calories)
      setHideCalories(hidden)
      writeBool('hide_calories', hidden)
    } catch {
      // A missing profile must not block Today. The API creates one on login.
    }
  }, [])

  const boot = useCallback(async () => {
    if (!cookieHeader(getApiBase())) {
      setStatus('anonymous')
      return
    }
    try {
      const me = await fetchMe()
      setUser(me.user)
      setStatus('authenticated')
      await loadProfile()
    } catch {
      clearSessionCookies()
      setStatus('anonymous')
      setUser(null)
    }
  }, [loadProfile])

  useEffect(() => {
    void boot()
  }, [boot])

  const authenticate = useCallback(
    async (password: string) => {
      const nextUser = await signIn(password)
      setUser(nextUser)
      setStatus('authenticated')
      setMainTab('today')
      await loadProfile()
    },
    [loadProfile],
  )

  const signOutNow = useCallback(async () => {
    await signOut()
    setUser(null)
    setProfile(null)
    setStatus('anonymous')
    setMainTab('today')
  }, [])

  const updateProfile = useCallback(async (patch: ProfilePatch) => {
    const next = await patchProfile(patch)
    setProfile(next)
    if (patch.hide_calories !== undefined) {
      setHideCalories(patch.hide_calories)
      writeBool('hide_calories', patch.hide_calories)
    }
  }, [])

  const changeBaseUrl = useCallback(
    async (value: string) => {
      const normalized = setApiBase(value)
      setBaseUrl(normalized)
      setUser(null)
      setProfile(null)
      if (cookieHeader(normalized)) {
        try {
          const me = await fetchMe()
          setUser(me.user)
          setStatus('authenticated')
          await loadProfile()
          return
        } catch {
          clearSessionCookies(normalized)
        }
      }
      setStatus('anonymous')
    },
    [loadProfile],
  )

  const bumpData = useCallback(() => setDataVersion((version) => version + 1), [])

  const value = useMemo<AppContextValue>(
    () => ({
      status,
      user,
      profile,
      hideCalories,
      baseUrl,
      mainTab,
      dataVersion,
      authenticate,
      signOutNow,
      reloadProfile: loadProfile,
      updateProfile,
      setMainTab,
      bumpData,
      changeBaseUrl,
    }),
    [
      status,
      user,
      profile,
      hideCalories,
      baseUrl,
      mainTab,
      dataVersion,
      authenticate,
      signOutNow,
      loadProfile,
      updateProfile,
      bumpData,
      changeBaseUrl,
    ],
  )

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>
}

export function useApp(): AppContextValue {
  const value = useContext(AppContext)
  if (!value) throw new Error('useApp must be used inside AppProvider.')
  return value
}
