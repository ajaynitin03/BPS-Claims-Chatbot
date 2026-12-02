import { Link } from "react-router-dom";
import { useApi } from "../api";
import { PageHead, State, when } from "../components/ui";
import "../styles/academy.css";

export default function Certificate() {
  const { data: me, error, loading } = useApi("/academy/me");
  const cert = me?.certificate;
  return (
    <>
      <div className="no-print"><PageHead title="Certificate"><Link className="button" to="/academy">Back to the course</Link>{cert && <button className="primary" onClick={() => window.print()}>Print or save as PDF</button>}</PageHead></div>
      <State loading={loading} error={error}>
        {me && !cert && <div className="empty">Pass the final assessment to earn your certificate. <Link to="/academy">Back to the course</Link></div>}
        {cert && (
          <article className="certificate" aria-label="Certificate of completion">
            <small>BPS Claims Academy</small>
            <h2>Certificate of completion</h2>
            <p>This certifies that</p>
            <h3>{cert.name}</h3>
            <p>has completed</p>
            <h4>{me.course.title}, {me.course.level}</h4>
            <p>including the video training, the knowledge check, the required simulator cases and the final assessment, with a final score of <b>{cert.score}%</b>.</p>
            <footer><span>Issued {when(cert.issued_at)}</span><span>Verification code <b>{cert.code}</b></span></footer>
          </article>
        )}
      </State>
    </>
  );
}
