# Cloud for Android

Cloud for Android is a native Rust and Slint client. Chat titles and messages are saved in `conversations.json` under Android's private app storage. Android does not currently have project folders. The client does not call the backend's conversation, attachment, memory, or research persistence APIs.

## Inference and privacy

On first launch, connect to a Cloud inference service using its HTTPS origin and access token. Connection settings remain in the app's private storage. Each chat request sends up to the latest 26 messages to `POST /api/mobile/chat`; the route streams model output and does not write the submitted conversation to the backend database. The configured model provider receives the request content to generate the answer. This is local history storage, not on-device model inference or end-to-end encryption.

Use an inference service and model provider you trust. To keep prompts off third-party hosted inference, configure the service to use an authorized local model endpoint. Android backup is disabled in this build; moving or uninstalling the app removes its private chat history. The client does not yet provide chat export or restore.

The mobile client currently supports text chat only. Research tools, Council mode, attachments, generated files, and memory remain desktop/browser features.

## Build environment

Slint's Android backend requires Android API 26 or later, Android NDK r30 or later for the prebuilt Skia renderer, and the Rust Android targets. Install `cargo-apk2`, then add the targets:

```sh
rustup target add aarch64-linux-android armv7-linux-androideabi x86_64-linux-android
```

From `apps/desktop`, `npm run android:dev` builds, installs, and launches on a connected device. `npm run android:build` creates a release APK. No APK is included in this source checkout; signing and physical-device verification remain release steps.
