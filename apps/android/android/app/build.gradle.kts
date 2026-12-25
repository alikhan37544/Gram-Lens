plugins {
  id("com.android.application")
  id("org.jetbrains.kotlin.android")
  id("com.margelo.nitroui")
}

android {
  namespace = "app.gramlens"
  compileSdk = 36
  ndkVersion = "29.0.14206865"
  defaultConfig {
    applicationId = "app.gramlens"
    minSdk = 26
    targetSdk = 36
    versionCode = 2
    versionName = "1.1.0"
  }
  signingConfigs {
    getByName("debug") {
      storeFile = file("debug.keystore")
      storePassword = "android"
      keyAlias = "androiddebugkey"
      keyPassword = "android"
    }
    // Release builds are signed only when a real keystore is supplied. Never
    // ship a release APK signed with the debug key.
    val releaseStore = System.getenv("GRAMLENS_KEYSTORE")
    if (releaseStore != null) {
      create("release") {
        storeFile = file(releaseStore)
        storePassword = System.getenv("GRAMLENS_KEYSTORE_PASSWORD")
        keyAlias = System.getenv("GRAMLENS_KEY_ALIAS")
        keyPassword = System.getenv("GRAMLENS_KEY_PASSWORD")
      }
    }
  }
  buildTypes {
    getByName("debug") {
      signingConfig = signingConfigs.getByName("debug")
    }
    getByName("release") {
      isMinifyEnabled = true
      isShrinkResources = true
      proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"))
      if (System.getenv("GRAMLENS_KEYSTORE") != null) {
        signingConfig = signingConfigs.getByName("release")
      }
    }
  }
}

dependencies {
  val runtime = project(":runtime")
  implementation(runtime)
}
