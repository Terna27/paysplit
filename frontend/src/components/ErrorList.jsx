// Shows API or form errors; role="alert" makes screen readers announce them
export default function ErrorList({ errors }) {
  if (!errors || errors.length === 0) return null;
  return (
    <div className="form-errors" role="alert">
      {errors.map((msg) => <p key={msg}>{msg}</p>)}
    </div>
  );
}
