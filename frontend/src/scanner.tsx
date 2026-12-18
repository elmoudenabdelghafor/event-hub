import { useEffect, useRef, useState } from "react";
import { Camera, ImageUp, ScanLine } from "lucide-react";
import jsQR from "jsqr";
import { useApi, message } from "./shared";

function decode(image: CanvasImageSource, w: number, h: number) {
  const canvas = document.createElement("canvas");
  const scale = Math.min(1, 1200 / Math.max(w, h));
  canvas.width = Math.round(w * scale);
  canvas.height = Math.round(h * scale);
  const ctx = canvas.getContext("2d")!;
  ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
  const data = ctx.getImageData(0, 0, canvas.width, canvas.height);
  return jsQR(data.data, data.width, data.height)?.data;
}
export function Scanner() {
  const video = useRef<HTMLVideoElement>(null);
  const [camera, start] = useState(false);
  const [code, set] = useState("");
  const [feedback, say] = useState("");
  const [busy, loading] = useState(false);
  const { call, refresh } = useApi();
  useEffect(() => {
    if (!camera) return;
    let active = true,
      stream: MediaStream | undefined,
      timer: number;
    async function capture() {
      try {
        const media = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: "environment" },
        });
        if (!active) {
          media.getTracks().forEach((t) => t.stop());
          return;
        }
        stream = media;
        const v = video.current!;
        v.srcObject = media;
        await v.play();
        if (!active) return;
        timer = window.setInterval(() => {
          if (v.readyState < 2) return;
          const found = decode(v, v.videoWidth, v.videoHeight);
          if (found) {
            set(found);
            start(false);
            say("Code scanned. Confirm admission below.");
          }
        }, 300);
      } catch {
        if (active) {
          say("Camera unavailable. Choose a QR image or paste a ticket code.");
          start(false);
        }
      }
    }
    capture();
    return () => {
      active = false;
      clearInterval(timer);
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, [camera]);
  async function upload(file: File) {
    start(false);
    set("");
    try {
      const image = await createImageBitmap(file);
      const value = decode(image, image.width, image.height);
      image.close();
      if (!value) throw new Error();
      set(value);
      say("Code scanned. Confirm admission below.");
    } catch {
      say("No readable QR code in this image.");
    }
  }
  return (
    <section className="panel narrow">
      <small>Entry desk</small>
      <h2>Ticket check-in</h2>
      <p>
        Scan a ticket for your organization. Confirming admission uses it once.
      </p>
      {camera && <video muted playsInline ref={video} />}
      <div className="actions">
        <button
          className="quiet"
          onClick={() => {
            start(!camera);
            say("");
            set("");
          }}
        >
          <Camera />
          {camera ? "Stop camera" : "Start camera"}
        </button>
        <label className="quiet upload">
          <ImageUp />
          QR image
          <input
            type="file"
            accept="image/*"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) upload(file);
              e.target.value = "";
            }}
          />
        </label>
      </div>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (busy) return;
          loading(true);
          start(false);
          try {
            await call("check-in", "POST", { code: code.trim() });
            say("Checked in successfully. Admit one guest.");
            set("");
            refresh();
          } catch (err) {
            say(message(err));
          } finally {
            loading(false);
          }
        }}
      >
        <label>
          Ticket code
          <textarea
            required
            maxLength={300}
            value={code}
            onChange={(e) => {
              set(e.target.value);
              say("");
            }}
            placeholder="Paste the signed code"
          />
        </label>
        <button disabled={!code.trim() || busy} className="primary">
          <ScanLine />
          Confirm check-in
        </button>
      </form>
      {feedback && (
        <p role="status" className="notice">
          {feedback}
        </p>
      )}
    </section>
  );
}
