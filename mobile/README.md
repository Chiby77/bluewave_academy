# Bluewave Academy — mobile app (Expo / React Native)

The app uses the same accounts, data and rules as the website. Its API is at `/api/mobile/` (code in `siteapp/api_mobile_v3.py`).

## Guest mode (no account needed)
- Home feed, announcements, blog
- Browsing exams
- The code IDE: run code in 30+ languages, with a rate limit per IP
- Diagram Studio (template generator)
- Reading the community
- Free downloads and past papers

## Signed-in features
- Sitting exams: timer, autosave, proctoring, code questions, practice feedback, full results
- Live classes and private lessons. These open in the browser, already signed in.
- AI tutor
- Saving code and diagrams
- Posting, voting and accepting answers in the community
- Notifications

## Run locally
```bash
cd mobile
npm install --legacy-peer-deps
npx expo start            # scan the QR code with Expo Go
```
To point the app at another server, set `EXPO_PUBLIC_API_URL=https://your-site` before running `expo start`.

## Build the Android APK
- **Automatic:** every push to `main` that touches `mobile/` runs `.github/workflows/mobile-apk.yml`. The APK is uploaded to the **mobile-latest** GitHub release.
- **EAS:** run `npx eas build -p android --profile preview`. The `preview` profile produces an APK, and `production` produces a Play Store AAB.
- **Local:** run `npm run build:apk:local` (needs the Android SDK and JDK 17).
