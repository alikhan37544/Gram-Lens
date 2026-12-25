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
  adoptSession,
  ApiError,
  clearSessionCookies,
  cookieHeader,
  fetchMe,
  getProfile,
  patchProfile,
  probeServer,
  setUnauthorizedHandler,
  signIn,
  signOut,
} from '../api/client'
import type { Profile, ProfilePatch, User } from '../api/types'
import {
  getApiBase,
  normalizeApiBase,
  readBool,
  setApiBase,
  writeBool,
} from '../lib/storage'
import type { MainTab } from '../components/BottomNav'

type AuthStatus = 'loading' | 'anonymous' | 'authenticated' | 'unreachable'

type AppContextValue = {
  status: AuthStatus
  user: User | null
  profile: Profile | null
  hideCalories: boolean
  baseUrl: string
  bootError: string
  mainTab: MainTab
  dataVersion: number
  authenticate: (password: string) => Promise<void>
  completeDeviceSignIn: (sessionToken: string, csrfToken: string) => Promise<void>
  signOutNow: () => Promise<void>
  reloadProfile: () => Promise<void>
  updateProfile: (patch: ProfilePatch) => Promise<void>
  retryBoot: () => Promise<void>
  setMainTab: (tab: MainTab) => void
  bumpData: () => void
  changeBaseUrl: (value: string) => Promise<string>
}

const AppContext = createContext<AppContextValue | null>(null)

export function AppProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>('loading')
  const [user, setUser] = useState<User | null>(null)
  const [profile, setProfile] = useState<Profile | null>(null)
  const [hideCalories, setHideCalories] = useState<boolean>(readBool('hide_calories', true))
  const [baseUrl, setBaseUrl] = useState<string>(getApiBase())
  const [bootError, setBootError] = useState('')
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
    setBootError('')
    try {
      const me = await fetchMe()
      setUser(me.user)
      setStatus('authenticated')
      await loadProfile()
    } catch (caught) {
      // Only an authenticated-but-expired session should be cleared. A flaky
      // network, a 500, or a server restart must not wipe the cookie jar.
      if (caught instanceof ApiError && caught.status === 401) {
        clearSessionCookies()
        setUser(null)
        setProfile(null)
        setStatus('anonymous')
        return
      }
      setBootError(
        caught instanceof ApiError
          ? caught.message
          : 'Could not reach the GramLens server. Check your connection and try again.',
      )
      setStatus('unreachable')
    }
  }, [loadProfile])

  useEffect(() => {
    void boot()
  }, [boot])

  // A 401 anywhere in the app drops the local session and returns to login.
  useEffect(() => {
    setUnauthorizedHandler(() => {
      clearSessionCookies()
      setUser(null)
      setProfile(null)
      setStatus('anonymous')
      setMainTab('today')
    })
    return () => setUnauthorizedHandler(null)
  }, [])

  const retryBoot = useCallback(async () => {
    setStatus('loading')
    await boot()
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

  const completeDeviceSignIn = useCallback(
    async (sessionToken: string, csrfToken: string) => {
      adoptSession(sessionToken, csrfToken)
      const me = await fetchMe()
      setUser(me.user)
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
      const normalized = normalizeApiBase(value)
      if (!normalized.ok) throw new Error(normalized.error)
      await probeServer(normalized.value)
      const saved = setApiBase(normalized.value)
      setBaseUrl(saved)
      setUser(null)
      setProfile(null)
      if (cookieHeader(saved)) {
        try {
          const me = await fetchMe()
          setUser(me.user)
          setStatus('authenticated')
          await loadProfile()
          return saved
        } catch {
          // An explicit server switch never carries the old session over. The
          // session is re-established by signing in on the new server.
          clearSessionCookies(saved)
        }
      }
      setStatus('anonymous')
      return saved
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
      bootError,
      mainTab,
      dataVersion,
      authenticate,
      completeDeviceSignIn,
      signOutNow,
      reloadProfile: loadProfile,
      updateProfile,
      retryBoot,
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
      bootError,
      mainTab,
      dataVersion,
      authenticate,
      completeDeviceSignIn,
      signOutNow,
      loadProfile,
      updateProfile,
      retryBoot,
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
