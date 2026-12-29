import React, { useCallback, useEffect, useRef, useState } from "react";
import { Camera, CheckCircle2, RefreshCw, RotateCcw, Upload, VideoOff } from "lucide-react";

interface LiveFaceCaptureProps {
  busy?: boolean;
  onRegister: (file: File) => Promise<void>;
}

export function LiveFaceCapture({ busy = false, onRegister }: LiveFaceCaptureProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  const [mode, setMode] = useState<"camera" | "upload">("camera");
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
  const [selectedDeviceId, setSelectedDeviceId] = useState<string>("");
  const [streamReady, setStreamReady] = useState(false);
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [capturedUrl, setCapturedUrl] = useState<string | null>(null);
  const [capturedFile, setCapturedFile] = useState<File | null>(null);

  const stopStream = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setStreamReady(false);
  }, []);

  const startCamera = useCallback(
    async (deviceId?: string) => {
      stopStream();
      setCameraError(null);
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        setCameraError("Live camera API is not available in this browser/window. Use Upload Photo instead.");
        return;
      }
      try {
        const videoConstraint: MediaTrackConstraints = deviceId
          ? { deviceId: { exact: deviceId }, width: { ideal: 1280 }, height: { ideal: 720 } }
          : { facingMode: "user", width: { ideal: 1280 }, height: { ideal: 720 } };

        const stream = await navigator.mediaDevices.getUserMedia({ video: videoConstraint, audio: false });
        streamRef.current = stream;

        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play();
        }
        setStreamReady(true);

        // Enumerate all cameras after permission is granted so labels populate
        const all = await navigator.mediaDevices.enumerateDevices();
        const videoInputs = all.filter((d) => d.kind === "videoinput");
        setDevices(videoInputs);
        if (!deviceId && videoInputs[0]?.deviceId) {
          setSelectedDeviceId(videoInputs[0].deviceId);
        }
      } catch (err) {
        const msg = (err as Error).message || "Unable to access camera.";
        setCameraError(
          msg.toLowerCase().includes("denied") || msg.toLowerCase().includes("permission")
            ? "Camera permission denied. Allow camera access in your browser/Windows settings, or switch to Upload Photo."
            : `Camera unavailable: ${msg}`,
        );
      }
    },
    [stopStream],
  );

  // Start/stop camera when mode changes or component unmounts
  useEffect(() => {
    if (mode === "camera" && !capturedUrl) {
      void startCamera(selectedDeviceId || undefined);
    } else {
      stopStream();
    }
    return () => {
      stopStream();
    };
  }, [mode, capturedUrl, selectedDeviceId, startCamera, stopStream]);

  // Clean up object URL when replaced or unmounted
  useEffect(() => {
    return () => {
      if (capturedUrl) URL.revokeObjectURL(capturedUrl);
    };
  }, [capturedUrl]);

  const handleCapture = () => {
    const video = videoRef.current;
    const canvas = canvasRef.current;
    if (!video || !canvas || video.videoWidth === 0) return;

    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    // Draw un-mirrored image so facial landmarks match real-world orientation
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

    canvas.toBlob(
      (blob) => {
        if (!blob) return;
        const file = new File([blob], `live_capture_${Date.now()}.jpg`, { type: "image/jpeg" });
        const preview = URL.createObjectURL(blob);
        setCapturedFile(file);
        setCapturedUrl(preview);
        stopStream();
      },
      "image/jpeg",
      0.92,
    );
  };

  const handleRetake = () => {
    if (capturedUrl) URL.revokeObjectURL(capturedUrl);
    setCapturedUrl(null);
    setCapturedFile(null);
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (capturedUrl) URL.revokeObjectURL(capturedUrl);
    setCapturedFile(file);
    setCapturedUrl(URL.createObjectURL(file));
  };

  const handleConfirmRegister = async () => {
    if (!capturedFile) return;
    await onRegister(capturedFile);
  };

  return (
    <div className="space-y-4">
      {/* Mode switcher */}
      <div className="grid grid-cols-2 gap-1.5 rounded-xl bg-slate-100 p-1">
        <button
          type="button"
          onClick={() => {
            handleRetake();
            setMode("camera");
          }}
          className={`flex items-center justify-center gap-2 rounded-lg py-2 text-xs font-semibold transition ${
            mode === "camera" ? "bg-white text-indigo-700 shadow-sm" : "text-slate-600 hover:text-slate-900"
          }`}
        >
          <Camera className="h-3.5 w-3.5" />
          Live Camera Capture
        </button>
        <button
          type="button"
          onClick={() => {
            handleRetake();
            setMode("upload");
          }}
          className={`flex items-center justify-center gap-2 rounded-lg py-2 text-xs font-semibold transition ${
            mode === "upload" ? "bg-white text-indigo-700 shadow-sm" : "text-slate-600 hover:text-slate-900"
          }`}
        >
          <Upload className="h-3.5 w-3.5" />
          Upload Photo
        </button>
      </div>

      {mode === "camera" && !capturedUrl && (
        <div className="space-y-3">
          {devices.length > 1 && (
            <div className="flex items-center gap-2">
              <label className="text-xs font-medium text-slate-600 shrink-0">Camera:</label>
              <select
                className="input-field py-1.5 text-xs"
                value={selectedDeviceId}
                onChange={(e) => setSelectedDeviceId(e.target.value)}
              >
                {devices.map((d, idx) => (
                  <option key={d.deviceId || idx} value={d.deviceId}>
                    {d.label || `Camera ${idx + 1}`}
                  </option>
                ))}
              </select>
            </div>
          )}

          <div className="relative overflow-hidden rounded-2xl bg-slate-950 aspect-video border border-slate-200">
            <video
              ref={videoRef}
              autoPlay
              playsInline
              muted
              className="h-full w-full object-cover -scale-x-100"
            />
            {streamReady && (
              <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
                <div className="h-[72%] w-[42%] rounded-full border-2 border-dashed border-emerald-400/85 shadow-[0_0_0_9999px_rgba(15,23,42,0.35)]" />
                <span className="absolute bottom-3 rounded-full bg-slate-900/75 px-3 py-1 text-[11px] font-medium text-white backdrop-blur-sm">
                  Align face inside the oval • Good lighting
                </span>
              </div>
            )}
            {!streamReady && !cameraError && (
              <div className="absolute inset-0 flex flex-col items-center justify-center text-slate-300 text-xs gap-2">
                <RefreshCw className="h-5 w-5 animate-spin" />
                Starting live camera preview...
              </div>
            )}
            {cameraError && (
              <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-slate-900 px-6 text-center text-xs text-slate-200">
                <VideoOff className="h-7 w-7 text-amber-400" />
                <p>{cameraError}</p>
                <button
                  type="button"
                  onClick={() => void startCamera(selectedDeviceId || undefined)}
                  className="btn-secondary py-1.5 px-3 text-xs mt-1"
                >
                  Retry Camera
                </button>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={handleCapture}
            disabled={!streamReady || busy}
            className="btn-primary w-full py-2.5"
          >
            <Camera className="h-4 w-4" />
            Capture Live Photo
          </button>
        </div>
      )}

      {mode === "upload" && !capturedUrl && (
        <label className="flex flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-slate-300 bg-slate-50 px-6 py-10 text-center cursor-pointer transition hover:border-indigo-400 hover:bg-indigo-50/30">
          <Upload className="h-6 w-6 text-indigo-500" />
          <span className="text-sm font-medium text-slate-700">Click to select a student photo</span>
          <span className="text-xs text-slate-500">JPEG, PNG, or WebP • Max 5 MB</span>
          <input
            type="file"
            accept="image/jpeg,image/png,image/webp"
            onChange={handleFileChange}
            className="hidden"
          />
        </label>
      )}

      {capturedUrl && (
        <div className="space-y-3">
          <div className="relative overflow-hidden rounded-2xl border border-emerald-200 bg-slate-950 aspect-video">
            <img src={capturedUrl} alt="Captured student face" className="h-full w-full object-cover" />
            <span className="absolute top-3 left-3 inline-flex items-center gap-1 rounded-full bg-emerald-600/90 px-2.5 py-0.5 text-[11px] font-semibold text-white">
              <CheckCircle2 className="h-3.5 w-3.5" />
              Ready to register
            </span>
          </div>
          <div className="flex gap-2">
            <button type="button" onClick={handleRetake} disabled={busy} className="btn-secondary flex-1">
              <RotateCcw className="h-4 w-4" />
              Retake
            </button>
            <button
              type="button"
              onClick={() => void handleConfirmRegister()}
              disabled={busy}
              className="btn-primary flex-1 bg-emerald-600 hover:bg-emerald-700"
            >
              <CheckCircle2 className="h-4 w-4" />
              {busy ? "Registering..." : "Register Biometric Face"}
            </button>
          </div>
        </div>
      )}

      <canvas ref={canvasRef} className="hidden" />
    </div>
  );
}
