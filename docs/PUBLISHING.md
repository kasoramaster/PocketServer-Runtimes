# Publishing Runtime Packages

## Before publishing

Every package must have:

1. A reproducible source revision and build recipe.
2. A documented upstream project, license, patches, and build dependencies.
3. A successful `tools/validate_runtime.py` run.
4. A device test on Android ARM64 using PocketServer's app-private runtime directory.
5. A security review of included files and third-party libraries.
6. A release note describing compatibility, limitations, and known issues.

Do not publish placeholder binaries, Linux desktop binaries, Termux-prefix-dependent binaries, or CLI tools as PHP-FPM.

## Release procedure

1. Place one or more validated runtime ZIPs in `release-assets/`.
2. Commit the files and open a pull request. CI validates every ZIP in that directory.
3. Merge after review.
4. Create and push a semantic version tag, for example `v1.0.0`:

   ```bash
   git tag v1.0.0
   git push origin v1.0.0
   ```

5. The tagged-release workflow attaches ZIP files from `release-assets/` to the GitHub Release.
6. Copy each release asset's exact download URL and SHA-256 into `catalog.json`, then merge the catalog update.
7. Verify the public catalog URL and the release download from a clean device/network.

The `Build PHP Android ARM64` workflow cross-compiles PHP CLI and PHP-FPM directly with the Android NDK and packages the outputs for validation. Build artifacts are not automatically added to the runtime catalog: device testing and a deliberate release publication are still required.
