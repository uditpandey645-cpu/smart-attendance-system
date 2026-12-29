/// <reference types="vite/client" />

interface Window {
  presentxElectron?: {
    isElectron: boolean;
    getAppInfo: () => Promise<{ name: string; version: string; platform: string; electron: string }>;
    openExternal: (url: string) => Promise<boolean>;
  };
}
