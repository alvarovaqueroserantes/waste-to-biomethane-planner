import type { NextPageContext } from 'next';

interface ErrorPageProps {
  statusCode?: number;
}

function ErrorPage({ statusCode }: ErrorPageProps) {
  return (
    <main style={{ minHeight: '100vh', display: 'grid', placeItems: 'center', background: '#f8fafc', color: '#0f172a' }}>
      <div style={{ textAlign: 'center', padding: '2rem' }}>
        <p style={{ fontSize: '0.75rem', fontWeight: 700, letterSpacing: '0.24em', textTransform: 'uppercase', color: '#64748b' }}>
          Biomethane Planner
        </p>
        <h1 style={{ marginTop: '0.75rem', fontSize: '2rem', fontWeight: 800 }}>
          {statusCode ? `Error ${statusCode}` : 'Application error'}
        </h1>
        <p style={{ marginTop: '0.75rem', color: '#475569' }}>
          The operator surface could not render this page.
        </p>
      </div>
    </main>
  );
}

ErrorPage.getInitialProps = ({ res, err }: NextPageContext): ErrorPageProps => {
  const statusCode = res?.statusCode ?? err?.statusCode ?? 500;
  return { statusCode };
};

export default ErrorPage;
