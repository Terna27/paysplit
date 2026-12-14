import Modal from "./Modal";

export default function VerifyModal({ email, onClose, onVerified }) {
  return (
    <Modal title="Check your email" subtitle={email} onClose={onClose}>
      <p>Open the confirmation link in your email, then return here to sign in.</p>
      <button type="button" className="btn-primary btn-block" onClick={onVerified}>Go to login</button>
    </Modal>
  );
}
