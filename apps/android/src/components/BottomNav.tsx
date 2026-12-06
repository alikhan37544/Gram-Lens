import { useSafeAreaInsets, Text, View } from 'nitro-ui-renderer'
import { Pressable } from './ui'
import { colors } from '../theme'
import captureIcon from '../assets/icons/capture.svg'
import settingsIcon from '../assets/icons/settings.svg'
import todayIcon from '../assets/icons/today.svg'
import { Icon } from './ui'

export type MainTab = 'today' | 'capture' | 'settings'

const tabs: { key: MainTab; label: string; icon: unknown }[] = [
  { key: 'today', label: 'Today', icon: todayIcon },
  { key: 'capture', label: 'Log meal', icon: captureIcon },
  { key: 'settings', label: 'Settings', icon: settingsIcon },
]

export function BottomNav({ tab, onChange }: { tab: MainTab; onChange: (tab: MainTab) => void }) {
  const insets = useSafeAreaInsets()
  return (
    <View
      layout={{
        position: 'absolute',
        left: 0,
        right: 0,
        bottom: 0,
        paddingTop: 8,
        paddingBottom: Math.max(8, insets.bottom),
        paddingLeft: 12 + insets.left,
        paddingRight: 12 + insets.right,
        borderWidth: 1,
        flexDirection: 'row',
        alignItems: 'center',
        justifyContent: 'space-between',
      }}
      style={{ background: colors.surface, borderColor: colors.line }}
    >
      {tabs.map((item) => {
        const active = tab === item.key
        const capture = item.key === 'capture'
        return (
          <Pressable
            key={item.key}
            onPress={() => onChange(item.key)}
            layout={{
              flex: 1,
              minHeight: 56,
              alignItems: 'center',
              justifyContent: 'center',
              gap: 3,
            }}
            style={{
              background: active && !capture ? colors.brandSoft : 'transparent',
              cornerRadius: 14,
            }}
          >
            <View
              layout={{
                width: capture ? 44 : 36,
                height: capture ? 44 : 28,
                alignItems: 'center',
                justifyContent: 'center',
              }}
              style={{
                background: capture ? colors.brand : 'transparent',
                cornerRadius: capture ? 999 : 9,
              }}
            >
              <Icon
                source={item.icon}
                size={capture ? 24 : 22}
                tint={capture ? colors.brandInk : active ? colors.brand : colors.muted}
              />
            </View>
            <Text
              fontSize={10}
              fontWeight="bold"
              color={active ? colors.brandStrong : colors.muted}
            >
              {item.label}
            </Text>
          </Pressable>
        )
      })}
    </View>
  )
}
