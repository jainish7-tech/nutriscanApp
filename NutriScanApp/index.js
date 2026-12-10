import { registerRootComponent } from 'expo';
import * as SecureStore from 'expo-secure-store';

import App from './App';

// Bind native hardware-backed Expo SecureStore for userApi session token storage
if (typeof globalThis !== 'undefined') {
  globalThis.__NUTRISCAN_SECURE_STORE__ = SecureStore;
}

// registerRootComponent calls AppRegistry.registerComponent('main', () => App);
// It also ensures that whether you load the app in Expo Go or in a native build,
// the environment is set up appropriately
registerRootComponent(App);
