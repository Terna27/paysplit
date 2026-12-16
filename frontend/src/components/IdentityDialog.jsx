import { useEffect, useRef } from "react";
import "./identity.css";

export default function IdentityDialog({url, onExit, message}) {
  const ref = useRef(null);
  useEffect(() => {
    const dialog = ref.current;
    dialog.showModal();
    const before = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { dialog.close(); document.body.style.overflow = before; };
  }, []);
  return <dialog className="identity-dialog" ref={ref} aria-labelledby="identity-heading"
    onCancel={event => {event.preventDefault(); onExit();}}>
    <header>
      <div><strong id="identity-heading">PaySplit · Verify your identity</strong>
        <p>Complete the Dojah check here. Allow camera access for your selfie.</p></div>
      <button type="button" className="btn-outline" onClick={onExit}>Close</button>
    </header>
    <iframe title="Dojah identity verification" src={url} referrerPolicy="strict-origin"
      sandbox="allow-scripts allow-same-origin allow-forms"
      allow="camera https://identity.dojah.io; geolocation https://identity.dojah.io" />
    <footer role="status">{message || "PaySplit is awaiting confirmation. If Dojah shows success without asking for ID or a selfie, close this window to check your status."}</footer>
  </dialog>;
}
