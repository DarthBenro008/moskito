import { MoskitoLogo } from '@/components/logo';
import { appName } from './shared';

/** The 1200×630 card of a docs page. Takumi renders it, so it only uses inline styles. */
export function OgCard({ title, description }: { title: string; description?: string }) {
  return (
    <div
      style={{
        display: 'flex',
        width: '100%',
        height: '100%',
        color: '#fdf6ee',
        backgroundColor: '#090807',
      }}
    >
      <div style={{ display: 'flex', width: 20, height: '100%', backgroundColor: '#ea580c' }} />
      <div style={{ display: 'flex', flexDirection: 'column', flex: 1, padding: '64px 72px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 20 }}>
          <MoskitoLogo width={64} height={64} />
          <span style={{ fontSize: 40, fontWeight: 700 }}>{appName}</span>
          <span style={{ fontSize: 40, color: '#b3a598' }}>Docs</span>
        </div>
        <div style={{ display: 'flex', flexDirection: 'column', marginTop: 'auto', gap: 24 }}>
          <span
            style={{
              fontSize: title.length > 32 ? 68 : 88,
              fontWeight: 800,
              lineHeight: 1.05,
              letterSpacing: '-0.03em',
            }}
          >
            {title}
          </span>
          {description && (
            <span style={{ fontSize: 34, lineHeight: 1.35, color: '#cbbdb0', lineClamp: 3 }}>{description}</span>
          )}
        </div>
      </div>
    </div>
  );
}
