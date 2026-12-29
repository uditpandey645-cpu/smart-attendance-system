import React, { useCallback, useEffect, useState } from "react";
import { Camera, Play, Plus, RefreshCw, Square } from "lucide-react";
import { apiRequest, API_BASE_URL } from "@/services/api";
import { supabase } from "@/services/supabase";
import { Badge, Modal, PageHeader } from "@/components/ui/Primitives";
import type { CameraDevice } from "@/types";

export function CamerasPage() {
  const [cameras, setCameras] = useState<CameraDevice[]>([]);
  const [discovered, setDiscovered] = useState<Array<{ device_index: number; name: string; width: number; height: number; fps: number }>>([]);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [previewLabel, setPreviewLabel] = useState<string>("");
  const [openAdd, setOpenAdd] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [form, setForm] = useState({
    name: "",
    device_index: 0,
    stream_url: "",
    source_type: "usb",
    classroom: "CR 304",
    resolution_width: 1280,
    resolution_height: 720,
    target_fps: 15,
    purpose: "both",
  });

  const load = useCallback(async () => {
    try {
      const list = await apiRequest<CameraDevice[]>("/cameras");
      setCameras(list);
    } catch (err) {
      setError((err as Error).message);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const discover = async () => {
    try {
      const res = await apiRequest<{ cameras: any[] }>("/cameras/discover");
      setDiscovered(res.cameras);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const addCamera = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiRequest("/cameras", {
        method: "POST",
        body: JSON.stringify({
          ...form,
          stream_url: form.stream_url || null,
          device_index: form.source_type === "usb" ? Number(form.device_index) : null,
        }),
      });
      setOpenAdd(false);
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const startCam = async (id: string) => {
    try {
      const res = await apiRequest<{ message: string; is_test_mode: boolean }>(`/cameras/${id}/start`, { method: "POST" });
      setPreviewLabel(res.is_test_mode ? "TEST MODE (no physical camera)" : res.message);
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const stopCam = async (id: string) => {
    await apiRequest(`/cameras/${id}/stop`, { method: "POST" });
    setPreviewUrl(null);
    await load();
  };

  const testSnapshot = async (cam: CameraDevice) => {
    try {
      if (!API_BASE_URL) {
        throw new Error("Backend API URL is not configured. Set VITE_API_BASE_URL in environment variables.");
      }
      const token = supabase ? (await supabase.auth.getSession()).data.session?.access_token : "";
      const resp = await fetch(`${API_BASE_URL}/cameras/${cam.id}/snapshot`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!resp.ok) throw new Error(`Snapshot failed (${resp.status})`);
      const isTest = resp.headers.get("X-PresentX-Test-Mode") === "true";
      const blob = await resp.blob();
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      setPreviewUrl(URL.createObjectURL(blob));
      setPreviewLabel(`${cam.name} — ${isTest ? "TEST MODE (no hardware camera)" : "Live Hardware Frame"}`);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <div>
      <PageHeader
        title="Camera Management"
        subtitle="OpenCV hardware camera discovery, RTSP/USB streams, classroom mapping & live snapshot verification"
        actions={
          <>
            <button onClick={() => void discover()} className="btn-secondary">
              <RefreshCw className="h-4 w-4" />
              Detect Cameras
            </button>
            <button onClick={() => setOpenAdd(true)} className="btn-primary">
              <Plus className="h-4 w-4" />
              Add Camera
            </button>
          </>
        }
      />

      {error && <div className="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">{error}</div>}

      {discovered.length > 0 && (
        <div className="card-surface mb-5 p-4">
          <p className="text-xs font-semibold text-slate-700 mb-2">Detected Connected Hardware Cameras:</p>
          <div className="flex flex-wrap gap-2">
            {discovered.map((d) => (
              <Badge key={d.device_index} tone="emerald">
                Index #{d.device_index} • {d.width}x{d.height} @ {Math.round(d.fps)}fps
              </Badge>
            ))}
          </div>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-7 grid gap-4 sm:grid-cols-2">
          {cameras.length === 0 ? (
            <div className="card-surface p-8 text-center text-xs text-slate-400 sm:col-span-2">
              No cameras configured yet. Click &ldquo;Add Camera&rdquo; to register a USB or RTSP classroom camera.
            </div>
          ) : (
            cameras.map((cam) => (
              <div key={cam.id} className="card-surface p-5 flex flex-col justify-between gap-3">
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="font-semibold text-slate-900">{cam.name}</h3>
                      <p className="text-xs text-slate-500">Room: {cam.classroom} • {cam.source_type.toUpperCase()}</p>
                    </div>
                    <Badge tone={cam.status === "streaming" ? "emerald" : cam.status === "error" ? "rose" : "slate"}>
                      {cam.status}
                    </Badge>
                  </div>
                  <p className="mt-2 text-xs text-slate-600">
                    {cam.resolution_width}×{cam.resolution_height} @ {cam.target_fps} FPS • Purpose: {cam.purpose}
                  </p>
                  {cam.last_error && <p className="mt-1 text-[11px] text-amber-700">{cam.last_error}</p>}
                </div>
                <div className="flex flex-wrap gap-2">
                  <button onClick={() => void startCam(cam.id)} className="btn-primary py-1.5 px-3 text-xs">
                    <Play className="h-3.5 w-3.5" />
                    Start
                  </button>
                  <button onClick={() => void stopCam(cam.id)} className="btn-secondary py-1.5 px-3 text-xs">
                    <Square className="h-3.5 w-3.5" />
                    Stop
                  </button>
                  <button onClick={() => void testSnapshot(cam)} className="btn-secondary py-1.5 px-3 text-xs">
                    <Camera className="h-3.5 w-3.5" />
                    Snapshot
                  </button>
                </div>
              </div>
            ))
          )}
        </div>

        <div className="lg:col-span-5">
          <div className="card-surface p-4">
            <p className="text-xs font-semibold text-slate-700 mb-2">Live Snapshot Preview</p>
            {previewUrl ? (
              <div>
                <img src={previewUrl} alt="Camera preview" className="w-full rounded-xl border border-slate-200" />
                <p className="mt-2 text-xs text-slate-500">{previewLabel}</p>
              </div>
            ) : (
              <div className="flex h-56 items-center justify-center rounded-xl border border-dashed border-slate-300 text-xs text-slate-400">
                Click &ldquo;Snapshot&rdquo; on a camera to test live capture.
              </div>
            )}
          </div>
        </div>
      </div>

      <Modal open={openAdd} title="Add Classroom Camera" onClose={() => setOpenAdd(false)}>
        <form onSubmit={addCamera} className="space-y-3 text-sm">
          <input className="input-field" placeholder="Camera Name (e.g., CR 304 Front)" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
          <div className="grid grid-cols-2 gap-3">
            <select className="input-field" value={form.source_type} onChange={(e) => setForm({ ...form, source_type: e.target.value })}>
              <option value="usb">USB / Webcam</option>
              <option value="rtsp">RTSP / IP Stream</option>
            </select>
            <input className="input-field" placeholder="Classroom" value={form.classroom} onChange={(e) => setForm({ ...form, classroom: e.target.value })} required />
          </div>
          {form.source_type === "usb" ? (
            <input type="number" className="input-field" placeholder="Device Index (0, 1, ...)" value={form.device_index} onChange={(e) => setForm({ ...form, device_index: Number(e.target.value) })} />
          ) : (
            <input className="input-field" placeholder="rtsp://..." value={form.stream_url} onChange={(e) => setForm({ ...form, stream_url: e.target.value })} />
          )}
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setOpenAdd(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Save Camera</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
