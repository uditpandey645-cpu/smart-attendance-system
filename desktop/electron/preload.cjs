const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("presentxElectron", {
  isElectron: true,
  getAppInfo: () => ipcRenderer.invoke("presentx:app-info"),
  openExternal: (url) => ipcRenderer.invoke("presentx:open-external", url),
});
