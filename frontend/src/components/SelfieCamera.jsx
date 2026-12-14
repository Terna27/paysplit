import { useEffect, useRef, useState } from "react";

// Shrink a photo to 640px wide JPEG so it uploads fast (about 50 KB)
function toSmallJpeg(source, width, height) {
  const scale = Math.min(1, 640 / width);
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(width * scale);
  canvas.height = Math.round(height * scale);
  canvas.getContext("2d").drawImage(source, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL("image/jpeg", 0.85);
}

// Takes a selfie with the webcam, or lets the user upload a photo if there is no camera.
// Calls onPhoto(dataUrl) with the picture, or onPhoto(null) when they retake it.
export default function SelfieCamera({ photo, onPhoto }) {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const [cameraOn, setCameraOn] = useState(false);
  const [problem, setProblem] = useState("");

  function stopCamera() {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    setCameraOn(false);
  }

  useEffect(() => stopCamera, []);   // turn the camera off when leaving the page

  // Once the round <video> is on the screen, connect the camera to it
  useEffect(() => {
    if (cameraOn && videoRef.current && streamRef.current) {
      videoRef.current.srcObject = streamRef.current;
      videoRef.current.play().catch(() => {});
    }
  }, [cameraOn]);

  async function startCamera() {
    setProblem("");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user" }, audio: false });
      streamRef.current = stream;
      setCameraOn(true);   // shows the <video>; the effect above connects the camera to it
    } catch {
      setProblem("We couldn't open your camera. Allow camera access in your browser, or upload a clear photo of your face instead.");
    }
  }

  function capture() {
    const v = videoRef.current;
    if (!v || !v.videoWidth) {
      setProblem("The camera isn't sending a picture. Check it isn't covered or used by another app, or upload a photo instead.");
      return;
    }
    onPhoto(toSmallJpeg(v, v.videoWidth, v.videoHeight));
    stopCamera();
  }

  function upload(e) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    if (!file.type.startsWith("image/")) return setProblem("Please choose a photo (JPG or PNG).");
    const img = new Image();
    img.onload = () => {
      onPhoto(toSmallJpeg(img, img.naturalWidth, img.naturalHeight));
      URL.revokeObjectURL(img.src);
    };
    img.onerror = () => setProblem("That photo couldn't be opened. Try another one.");
    img.src = URL.createObjectURL(file);
  }

  if (photo) {
    return (
      <div className="selfie">
        <img src={photo} alt="Your selfie" className="selfie-frame" />
        <button type="button" className="btn-outline" onClick={() => onPhoto(null)}>Retake</button>
      </div>
    );
  }

  return (
    <div className="selfie">
      {cameraOn ? (
        <>
          <video ref={videoRef} autoPlay playsInline muted className="selfie-frame mirror" />
          <div className="page-actions">
            <button type="button" className="btn-primary" onClick={capture}>Take photo</button>
            <button type="button" className="btn-outline" onClick={stopCamera}>Cancel</button>
          </div>
        </>
      ) : (
        <>
          <div className="selfie-frame selfie-empty" aria-hidden="true">🙂</div>
          <div className="page-actions">
            <button type="button" className="btn-primary" onClick={startCamera}>Open camera</button>
            <label className="btn-outline">
              Upload a photo
              <input type="file" accept="image/*" capture="user" onChange={upload} className="sr-only" />
            </label>
          </div>
        </>
      )}
      {problem && <p className="form-errors">{problem}</p>}
      <ul className="muted small tips">
        <li>Face the camera in good light</li>
        <li>No glasses, cap or face covering</li>
        <li>Only your face in the picture</li>
      </ul>
    </div>
  );
}
