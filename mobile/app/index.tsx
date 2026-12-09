import { Redirect } from 'expo-router';

// Guest-first: everyone lands on Home; features that need an account ask for it in place.
export default function Index() {
  return <Redirect href="/(tabs)" />;
}
