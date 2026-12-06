import { View } from 'nitro-ui-renderer'
import type { StackNavigationProp } from 'nitro-ui-navigation'
import { BottomNav } from '../components/BottomNav'
import { useApp } from '../state/AppContext'
import { TodayScreen } from './TodayScreen'
import { CaptureScreen } from './CaptureScreen'
import { SettingsScreen } from './SettingsScreen'
import { colors } from '../theme'
import type { RootStackParamList } from '../navigation'

type Navigation = StackNavigationProp<RootStackParamList, 'Main'>

export function MainScreen({ navigation }: { navigation: Navigation }) {
  const { mainTab, setMainTab } = useApp()
  return (
    <View layout={{ flex: 1 }} style={{ background: colors.bg }}>
      {mainTab === 'today' ? (
        <TodayScreen navigation={navigation} />
      ) : mainTab === 'capture' ? (
        <CaptureScreen navigation={navigation} />
      ) : (
        <SettingsScreen navigation={navigation} />
      )}
      <BottomNav tab={mainTab} onChange={setMainTab} />
    </View>
  )
}
