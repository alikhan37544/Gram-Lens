import { Image, Text, View } from 'nitro-ui-renderer'
import { createStackNavigator, NavigationContainer } from 'nitro-ui-navigation'
import { AppProvider, useApp } from './state/AppContext'
import { LoginScreen } from './screens/LoginScreen'
import { ServerUnreachableScreen } from './screens/ServerUnreachableScreen'
import { MainScreen } from './screens/MainScreen'
import { ProcessingScreen } from './screens/ProcessingScreen'
import { ReviewScreen } from './screens/ReviewScreen'
import { LegalScreen } from './screens/LegalScreen'
import { colors } from './theme'
import type { RootStackParamList } from './navigation'
import leaf from './assets/icons/leaf.svg'

const Stack = createStackNavigator<RootStackParamList>()

function Splash() {
  return (
    <View
      layout={{ flex: 1, alignItems: 'center', justifyContent: 'center', gap: 14 }}
      style={{ background: colors.bg }}
    >
      <View
        layout={{ width: 76, height: 76, alignItems: 'center', justifyContent: 'center' }}
        style={{ background: colors.brand, cornerRadius: 26 }}
      >
        <Image
          image={leaf}
          resizeMode="contain"
          layout={{ width: 40, height: 40 }}
          style={{ tintColor: colors.brandInk }}
        />
      </View>
      <Text fontSize={32} fontWeight="bold" color={colors.ink}>
        GramLens
      </Text>
      <Text fontSize={13} color={colors.muted}>
        Opening your kitchen notebook…
      </Text>
    </View>
  )
}

function Root() {
  const { status } = useApp()

  if (status === 'loading') return <Splash />
  if (status === 'anonymous') return <LoginScreen />
  if (status === 'unreachable') return <ServerUnreachableScreen />

  return (
    <NavigationContainer>
      <Stack.Navigator initialRouteName="Main" screenOptions={{ headerShown: false }}>
        <Stack.Screen name="Main" component={MainScreen} />
        <Stack.Screen name="Processing" component={ProcessingScreen} />
        <Stack.Screen name="Review" component={ReviewScreen} />
        <Stack.Screen name="Legal" component={LegalScreen} />
      </Stack.Navigator>
    </NavigationContainer>
  )
}

export function App() {
  return (
    <AppProvider>
      <Root />
    </AppProvider>
  )
}
