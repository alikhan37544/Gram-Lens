import { useMemo, type ComponentProps, type ReactNode } from 'react'
import {
  Image,
  ScrollView,
  ScrollViewContent,
  TapGestureRecognizer,
  Text,
  useSafeAreaInsets,
  View,
} from 'nitro-ui-renderer'
import { colors, radius, space } from '../theme'

type ViewProps = ComponentProps<typeof View>
type TextProps = ComponentProps<typeof Text>

/* ------------------------------------------------------------------ */
/* Screen shell                                                       */
/* ------------------------------------------------------------------ */

export function Page({
  children,
  scroll = true,
  bottomPadding = 112,
}: {
  children: ReactNode
  scroll?: boolean
  bottomPadding?: number
}) {
  const insets = useSafeAreaInsets()
  if (!scroll) {
    return (
      <View layout={{ flex: 1 }} style={{ background: colors.bg }}>
        <View
          layout={{
            flex: 1,
            paddingTop: insets.top + 10,
            paddingLeft: insets.left,
            paddingRight: insets.right,
          }}
        >
          {children}
        </View>
      </View>
    )
  }
  return (
    <View layout={{ flex: 1 }} style={{ background: colors.bg }}>
      <ScrollView layout={{ flex: 1 }} showsVerticalScrollIndicator={false}>
        <ScrollViewContent
          layout={{
            paddingTop: insets.top + 18,
            paddingLeft: insets.left + 18,
            paddingRight: insets.right + 18,
            paddingBottom: insets.bottom + bottomPadding,
          }}
        >
          {children}
        </ScrollViewContent>
      </ScrollView>
    </View>
  )
}

export function Header({
  kicker,
  title,
  subtitle,
  right,
}: {
  kicker?: string
  title: string
  subtitle?: string
  right?: ReactNode
}) {
  return (
    <View
      layout={{
        flexDirection: 'row',
        alignItems: 'flex-start',
        justifyContent: 'space-between',
        gap: 12,
        marginBottom: 20,
      }}
    >
      <View layout={{ flex: 1 }}>
        {kicker ? (
          <Text
            fontSize={11}
            fontWeight="bold"
            color={colors.muted}
            layout={{ marginBottom: 4 }}
          >
            {kicker.toUpperCase()}
          </Text>
        ) : null}
        <Text fontSize={34} fontWeight="bold" color={colors.ink} lineHeight={38}>
          {title}
        </Text>
        {subtitle ? (
          <Text fontSize={14} color={colors.muted} lineHeight={20} layout={{ marginTop: 6 }}>
            {subtitle}
          </Text>
        ) : null}
      </View>
      {right}
    </View>
  )
}

export function SectionTitle({
  children,
  right,
}: {
  children: string
  right?: ReactNode
}) {
  return (
    <View
      layout={{
        flexDirection: 'row',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: 10,
        marginTop: 24,
        marginBottom: 10,
      }}
    >
      <Text fontSize={21} fontWeight="bold" color={colors.ink}>
        {children}
      </Text>
      {right}
    </View>
  )
}

/* ------------------------------------------------------------------ */
/* Pressable / buttons                                                */
/* ------------------------------------------------------------------ */

export function Pressable({
  children,
  onPress,
  disabled = false,
  layout,
  style,
}: {
  children: ReactNode
  onPress: () => void
  disabled?: boolean
  layout?: ViewProps['layout']
  style?: ViewProps['style']
}) {
  const gesture = useMemo(() => {
    const tap = new TapGestureRecognizer()
    tap.onTap = () => {
      if (!disabled) onPress()
    }
    return tap
  }, [onPress, disabled])

  return (
    <View
      layout={layout}
      style={style}
      gestureRecognizers={disabled ? undefined : [gesture]}
      isUserInteractionEnabled={!disabled}
    >
      {children}
    </View>
  )
}

export type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger' | 'accent'

const buttonStyles: Record<ButtonVariant, { background: string; borderColor?: string; color: string }> = {
  primary: { background: colors.brand, color: colors.brandInk },
  secondary: { background: colors.surface, borderColor: colors.lineStrong, color: colors.ink },
  ghost: { background: 'transparent', color: colors.brand },
  danger: { background: colors.dangerSoft, borderColor: colors.danger, color: colors.danger },
  accent: { background: colors.accentSolid, color: colors.accentSoft },
}

export function Button({
  label,
  onPress,
  variant = 'primary',
  disabled = false,
  compact = false,
  fullWidth = true,
}: {
  label: string
  onPress: () => void
  variant?: ButtonVariant
  disabled?: boolean
  compact?: boolean
  fullWidth?: boolean
}) {
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled}
      layout={{
        minHeight: compact ? 46 : 54,
        paddingHorizontal: compact ? 14 : 20,
        borderWidth: variant === 'ghost' ? 0 : 1,
        alignItems: 'center',
        justifyContent: 'center',
        alignSelf: fullWidth ? 'stretch' : 'flex-start',
      }}
      style={{
        opacity: disabled ? 0.5 : 1,
        background: buttonStyles[variant].background,
        borderColor: buttonStyles[variant].borderColor ?? 'transparent',
        cornerRadius: compact ? 12 : 15,
      }}
    >
      <Text
        fontSize={compact ? 13 : 15}
        fontWeight="bold"
        color={buttonStyles[variant].color}
        textAlign="center"
        numberOfLines={1}
        ellipsizeMode="clip"
      >
        {label}
      </Text>
    </Pressable>
  )
}

export function Chip({
  label,
  selected = false,
  onPress,
  disabled = false,
}: {
  label: string
  selected?: boolean
  onPress: () => void
  disabled?: boolean
}) {
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled}
      layout={{
        minHeight: 44,
        paddingHorizontal: 14,
        borderWidth: 1,
        alignItems: 'center',
        justifyContent: 'center',
      }}
      style={{
        opacity: disabled ? 0.45 : 1,
        background: selected ? colors.brandSoft : colors.surface,
        borderColor: selected ? colors.brand : colors.lineStrong,
        cornerRadius: 999,
      }}
    >
      <Text
        fontSize={13}
        fontWeight={selected ? 'bold' : 'medium'}
        color={selected ? colors.brandStrong : colors.inkSoft}
      >
        {label}
      </Text>
    </Pressable>
  )
}

/* ------------------------------------------------------------------ */
/* Surfaces                                                           */
/* ------------------------------------------------------------------ */

export function Card({
  children,
  layout,
  tone = 'plain',
}: {
  children: ReactNode
  layout?: ViewProps['layout']
  tone?: 'plain' | 'tint' | 'soft'
}) {
  const backgrounds = {
    plain: colors.surface,
    tint: colors.brandSoft,
    soft: colors.surface2,
  }
  return (
    <View
      layout={{ borderWidth: 1, padding: 16, ...(layout ?? {}) }}
      style={{
        background: backgrounds[tone],
        borderColor: tone === 'tint' ? colors.brand : colors.line,
        cornerRadius: radius.lg,
      }}
    >
      {children}
    </View>
  )
}

export function Divider() {
  return (
    <View
      layout={{ height: 1, marginVertical: 14 }}
      style={{ background: colors.line }}
    />
  )
}

export function Badge({
  label,
  tone = 'neutral',
}: {
  label: string
  tone?: 'neutral' | 'high' | 'medium' | 'low' | 'brand' | 'accent'
}) {
  const palette = {
    neutral: { background: colors.surface2, color: colors.inkSoft },
    high: { background: colors.successSoft, color: colors.success },
    medium: { background: colors.amberSoft, color: colors.amber },
    low: { background: colors.dangerSoft, color: colors.danger },
    brand: { background: colors.brandSoft, color: colors.brandStrong },
    accent: { background: colors.accentSoft, color: colors.accentText },
  }[tone]
  return (
    <View
      layout={{ paddingHorizontal: 9, paddingVertical: 3, }}
      style={{ background: palette.background, cornerRadius: 999 }}
    >
      <Text fontSize={11} fontWeight="bold" color={palette.color}>
        {label}
      </Text>
    </View>
  )
}

export function Notice({
  children,
  tone = 'neutral',
}: {
  children: string
  tone?: 'neutral' | 'warning' | 'danger' | 'success'
}) {
  const palette = {
    neutral: { background: colors.surface2, borderColor: colors.line, color: colors.inkSoft },
    warning: { background: colors.amberSoft, borderColor: colors.amber, color: colors.amber },
    danger: { background: colors.dangerSoft, borderColor: colors.danger, color: colors.danger },
    success: { background: colors.successSoft, borderColor: colors.success, color: colors.success },
  }[tone]
  return (
    <View
      layout={{ borderWidth: 1, padding: 13 }}
      style={{ background: palette.background, borderColor: palette.borderColor, cornerRadius: 14 }}
    >
      <Text fontSize={13} color={palette.color} lineHeight={19}>
        {children}
      </Text>
    </View>
  )
}

export function ProgressBar({ progress, tone = 'brand' }: { progress: number; tone?: 'brand' | 'accent' }) {
  const clamped = Math.max(0, Math.min(1, progress))
  return (
    <View
      layout={{ height: 10, overflow: 'hidden' }}
      style={{ background: colors.surface3, cornerRadius: 999 }}
    >
      <View
        layout={{ height: 10, width: `${Math.max(2, clamped * 100)}%` }}
        style={{ background: tone === 'brand' ? colors.brand : colors.accent, cornerRadius: 999 }}
      />
    </View>
  )
}

export function MacroBar({
  label,
  value,
  goal,
  color,
  hidden,
}: {
  label: string
  value: number
  goal?: number
  color: string
  hidden: boolean
}) {
  const ratio = goal && goal > 0 ? Math.min(1, value / goal) : 0
  return (
    <View layout={{ gap: 5 }}>
      <View layout={{ flexDirection: 'row', justifyContent: 'space-between' }}>
        <Text fontSize={12} fontWeight="bold" color={colors.inkSoft}>
          {label}
        </Text>
        <Text fontSize={12} color={colors.muted}>
          {hidden ? 'hidden' : goal ? `${Math.round(value)} / ${Math.round(goal)} g` : `${Math.round(value)} g`}
        </Text>
      </View>
      <View
        layout={{ height: 7, overflow: 'hidden' }}
        style={{ background: colors.surface3, cornerRadius: 999 }}
      >
        <View
          layout={{ height: 7, width: `${Math.max(3, ratio * 100)}%` }}
          style={{ background: color, cornerRadius: 999 }}
        />
      </View>
    </View>
  )
}

export function EmptyState({
  icon,
  title,
  body,
  action,
}: {
  icon?: ReactNode
  title: string
  body: string
  action?: ReactNode
}) {
  return (
    <View
      layout={{
        borderWidth: 1.5,
        paddingVertical: 30,
        paddingHorizontal: 22,
        alignItems: 'center',
        gap: 10,
      }}
      style={{ background: colors.surface, borderColor: colors.lineStrong, cornerRadius: radius.xl }}
    >
      {icon}
      <Text fontSize={22} fontWeight="bold" color={colors.ink} textAlign="center">
        {title}
      </Text>
      <Text fontSize={13} color={colors.muted} textAlign="center" lineHeight={19}>
        {body}
      </Text>
      {action ? <View layout={{ marginTop: 6, alignSelf: 'stretch' }}>{action}</View> : null}
    </View>
  )
}

export function Field({
  label,
  help,
  children,
}: {
  label: string
  help?: string
  children: ReactNode
}) {
  return (
    <View layout={{ gap: 6 }}>
      <Text fontSize={13} fontWeight="bold" color={colors.inkSoft}>
        {label}
      </Text>
      {children}
      {help ? (
        <Text fontSize={12} color={colors.muted} lineHeight={17}>
          {help}
        </Text>
      ) : null}
    </View>
  )
}

export function Row({
  children,
  gap = space.sm,
  align = 'center',
  justify = 'flex-start',
}: {
  children: ReactNode
  gap?: number
  align?: 'flex-start' | 'center' | 'flex-end' | 'stretch'
  justify?: 'flex-start' | 'center' | 'flex-end' | 'space-between'
}) {
  return (
    <View layout={{ flexDirection: 'row', alignItems: align, justifyContent: justify, gap }}>
      {children}
    </View>
  )
}

export function Icon({ source, size = 22, tint = colors.brand }: { source: unknown; size?: number; tint?: string }) {
  return (
    <Image
      image={source as never}
      resizeMode="contain"
      layout={{ width: size, height: size }}
      style={{ tintColor: tint }}
    />
  )
}

export function Disclaimer() {
  return (
    <View layout={{ marginTop: 26 }}>
      <View layout={{ height: 1, marginBottom: 16 }} style={{ background: colors.line }} />
      <Text fontSize={11} color={colors.muted} lineHeight={17}>
        GramLens estimates portions from photos and your notes. Values are approximate, not medical
        or clinical advice. Always check allergens and ingredients yourself.
      </Text>
    </View>
  )
}

export function MenuLabel({ children }: { children: ReactNode }) {
  return (
    <Text fontSize={11} fontWeight="bold" color={colors.muted} layout={{ marginBottom: 4 }}>
      {String(children).toUpperCase()}
    </Text>
  )
}

export type { TextProps }
