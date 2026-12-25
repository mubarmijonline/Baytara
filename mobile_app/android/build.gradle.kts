allprojects {
    repositories {
        google()
        mavenCentral()
    }

    // One Media3 for both players, at the version VdoCipher's SDK was built with.
    //
    // vdocipher_flutter 2.8.5 (SDK 1.29.9) compares the Media3 it finds with 1.8 and refuses
    // to load any video when the major or minor differs (their error 1203). video_player
    // asks for 1.9.2 and Gradle picks the highest, so every paid lesson failed in the app
    // while the free self-hosted ones played (client, 2026-12-24).
    //
    // Forced in every module, so video_player is compiled against it too: an incompatible
    // call breaks the build here, not the lesson on a phone. Change this together with the
    // vdocipher_flutter version; test/media3_version_test.dart holds the pair.
    configurations.all {
        resolutionStrategy.eachDependency {
            if (requested.group == "androidx.media3") {
                useVersion("1.8.0")
                because("vdocipher_flutter 2.8.5 requires Media3 1.8.x")
            }
        }
    }
}

val newBuildDir: Directory =
    rootProject.layout.buildDirectory
        .dir("../../build")
        .get()
rootProject.layout.buildDirectory.value(newBuildDir)

subprojects {
    val newSubprojectBuildDir: Directory = newBuildDir.dir(project.name)
    project.layout.buildDirectory.value(newSubprojectBuildDir)
}
subprojects {
    project.evaluationDependsOn(":app")
}

tasks.register<Delete>("clean") {
    delete(rootProject.layout.buildDirectory)
}
