import React, { useState } from 'react';
import { useAuth } from '../contexts/AuthContext';
import { Navigate } from 'react-router-dom';
import { toast } from 'react-toastify';

const API_URL = process.env.REACT_APP_API_URL || window.location.origin;

/* ─── Injected keyframe animations ───────────────────────────── */
const GL_STYLES = `
  @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@400;500;600;700&family=DM+Sans:wght@400;500;600&display=swap');

  @keyframes gl-pulse   { 0%{transform:scale(1);opacity:.5} 100%{transform:scale(1.2);opacity:.9} }
  @keyframes gl-float   { 0%,100%{transform:translateY(0)} 50%{transform:translateY(-10px)} }
  @keyframes gl-blink   { 0%,100%{opacity:.3} 50%{opacity:1} }
  @keyframes gl-slidein { from{opacity:0;transform:translateY(14px)} to{opacity:1;transform:translateY(0)} }
  @keyframes gl-spinL   { from{transform:rotate(0deg)}   to{transform:rotate(360deg)} }
  @keyframes gl-spinR   { from{transform:rotate(0deg)}   to{transform:rotate(-360deg)} }
  @keyframes gl-spin    { to{transform:rotate(360deg)} }

  .gl-brand       { animation: gl-slidein .5s ease forwards; }
  .gl-card-float  { animation: gl-float 9s ease-in-out infinite; }
  .gl-status-dot  { animation: gl-blink 2s ease-in-out infinite; }
  .gl-gear-l      { animation: gl-spinL 14s linear infinite; transform-origin: center; }
  .gl-gear-r      { animation: gl-spinR  9s linear infinite; transform-origin: center; }
  .gl-gear-sm     { animation: gl-spinL 18s linear infinite; transform-origin: center; }

  .gl-tab-active {
    background: linear-gradient(135deg,#1B5E20,#43A047) !important;
    color: #fff !important;
    box-shadow: 0 4px 18px rgba(46,125,50,.42) !important;
  }
  .gl-input:focus {
    border-color: #43A047 !important;
    box-shadow: 0 0 0 3px rgba(46,125,50,.12) !important;
    background: #fff !important;
  }
  .gl-btn-primary:hover {
    transform: translateY(-2px) !important;
    box-shadow: 0 12px 34px rgba(46,125,50,.50) !important;
  }
  .gl-btn-primary:active { transform: translateY(0) !important; }
  .gl-pw-btn:hover       { color: #43A047 !important; }
  .gl-force-btn:hover    { background: rgba(245,158,11,.1) !important; }
  .gl-force-in           { animation: gl-slidein .28s ease; }
`;

/* ─── Shared style tokens ─────────────────────────────────────── */
const S = {
  input: {
    width: '100%', padding: '12px 16px',
    border: '1.5px solid rgba(15,23,42,.11)', borderRadius: 11,
    fontSize: '.91rem', background: 'rgba(255,255,255,.75)',
    outline: 'none', color: '#0F172A', boxSizing: 'border-box',
    fontFamily: "'DM Sans',sans-serif", transition: 'border-color .22s,box-shadow .22s',
  },
  label: {
    display: 'block', fontSize: '.81rem', fontWeight: 600,
    color: '#374151', marginBottom: 7,
  },
  btnPrimary: {
    width: '100%', padding: '14px',
    background: 'linear-gradient(135deg,#1B5E20,#43A047)',
    color: '#fff', border: 'none', borderRadius: 12,
    fontSize: '.91rem', fontWeight: 700, cursor: 'pointer',
    boxShadow: '0 6px 22px rgba(46,125,50,.38)', letterSpacing: '.3px',
    transition: 'transform .22s,box-shadow .22s',
    fontFamily: "'DM Sans',sans-serif",
    display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8,
  },
};

/* ─── SVG Icons ───────────────────────────────────────────────── */
const Bolt = () => (
  <svg width="26" height="26" viewBox="0 0 24 24" fill="none"
    stroke="#fff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2" />
  </svg>
);
const UserIcon = () => (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
    <circle cx="12" cy="7" r="4" />
  </svg>
);
const BriefcaseIcon = () => (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <rect x="2" y="7" width="20" height="14" rx="2" />
    <path d="M16 21V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16" />
  </svg>
);
const ArrowIcon = () => (
  <svg width="15" height="15" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
    <line x1="5" y1="12" x2="19" y2="12" />
    <polyline points="12 5 19 12 12 19" />
  </svg>
);
const SpinnerIcon = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="2.5" strokeLinecap="round"
    style={{ animation: 'gl-spin .9s linear infinite' }}>
    <path d="M21 12a9 9 0 1 1-6.219-8.56" />
  </svg>
);
const EyeIcon = ({ slash }) => slash ? (
  <svg width="15" height="15" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8
             a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4
             c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19
             m-6.72-1.07a3 3 0 1 1-4.24-4.24"/>
    <line x1="1" y1="1" x2="23" y2="23" />
  </svg>
) : (
  <svg width="15" height="15" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" />
    <circle cx="12" cy="12" r="3" />
  </svg>
);

/* ─── Gear component ──────────────────────────────────────────── */
function Gear({ cx, cy, r, spinClass, color = '#B0BEC5', bgColor, teeth = 8 }) {
  const inner = r * 0.67;
  const outer = r + r * 0.38;
  const th = r * 0.38;
  const tw = r * 0.27;
  const d45Offset = r * 0.73;
  return (
    <g style={{ transformOrigin: `${cx}px ${cy}px` }} className={spinClass}>
      <circle cx={cx} cy={cy} r={r} fill={color} />
      <circle cx={cx} cy={cy} r={inner} fill={bgColor || 'rgba(235,244,255,0.9)'} />
      <circle cx={cx} cy={cy} r={r * 0.22} fill={color} />
      {/* Cardinal teeth */}
      <rect x={cx - tw / 2} y={cy - outer} width={tw} height={th} rx="2" fill={color} />
      <rect x={cx - tw / 2} y={cy + r} width={tw} height={th} rx="2" fill={color} />
      <rect x={cx - outer} y={cy - tw / 2} width={th} height={tw} rx="2" fill={color} />
      <rect x={cx + r} y={cy - tw / 2} width={th} height={tw} rx="2" fill={color} />
      {/* Diagonal teeth via transform */}
      {[45, 135, 225, 315].map((angle) => (
        <rect
          key={angle}
          x={cx - tw / 2} y={cy - outer}
          width={tw} height={th} rx="2" fill={color}
          transform={`rotate(${angle},${cx},${cy})`}
        />
      ))}
    </g>
  );
}

/* ─── Industrial SVG background ──────────────────────────────── */
function MachineryBackground() {
  return (
    <svg
      style={{
        position: 'absolute', inset: 0,
        width: '100%', height: '100%',
        pointerEvents: 'none', zIndex: 3,
      }}
      viewBox="0 0 1440 900"
      xmlns="http://www.w3.org/2000/svg"
      preserveAspectRatio="xMidYMid slice"
    >
      <defs>
        <pattern id="gl-gs" width="40" height="40" patternUnits="userSpaceOnUse">
          <path d="M40 0L0 0 0 40" fill="none" stroke="rgba(46,125,50,0.07)" strokeWidth="0.5" />
        </pattern>
        <pattern id="gl-gl" width="200" height="200" patternUnits="userSpaceOnUse">
          <path d="M200 0L0 0 0 200" fill="none" stroke="rgba(21,101,192,0.05)" strokeWidth="1" />
        </pattern>
      </defs>
      <rect width="1440" height="900" fill="url(#gl-gs)" />
      <rect width="1440" height="900" fill="url(#gl-gl)" />

      {/* Soft white fog behind center card area */}
      <ellipse cx="720" cy="450" rx="480" ry="380" fill="rgba(255,255,255,0.28)" />

      {/* ── TOP-LEFT GEARS ── */}
      <g opacity="0.5">
        <Gear cx={100} cy={100} r={60} spinClass="gl-gear-l" color="#B0BEC5" />
        <Gear cx={200} cy={82} r={36} spinClass="gl-gear-r" color="#90A4AE" />
        <circle cx="163" cy="100" r="4" fill="#607D8B" opacity="0.6" />
        {/* Circuit trace down */}
        <line x1="100" y1="163" x2="100" y2="220" stroke="rgba(46,125,50,0.25)" strokeWidth="1" strokeDasharray="4 7" />
        <circle cx="100" cy="220" r="3" fill="rgba(46,125,50,0.35)" />
        <line x1="100" y1="220" x2="200" y2="220" stroke="rgba(46,125,50,0.2)" strokeWidth="1" strokeDasharray="3 6" />
      </g>

      {/* ── TOP-RIGHT: Cloud + WiFi ── */}
      <g transform="translate(1140,30)" opacity="0.5">
        <path d="M50,68 Q14,68 14,46 Q14,26 34,26 Q36,6 60,10 Q80,0 96,18 Q116,16 118,34 Q130,34 130,50 Q130,68 110,68 Z"
          fill="#90CAF9" stroke="#42A5F5" strokeWidth="1.2" />
        {/* Cloud gear */}
        <g transform="translate(108,20)">
          <circle r="14" fill="#B0BEC5" /><circle r="9" fill="#90CAF9" /><circle r="3.5" fill="#B0BEC5" />
          <rect x="-4" y="-18" width="8" height="10" rx="1.5" fill="#B0BEC5" />
          <rect x="-4" y="8" width="8" height="10" rx="1.5" fill="#B0BEC5" />
          <rect x="-18" y="-4" width="10" height="8" rx="1.5" fill="#B0BEC5" />
          <rect x="8" y="-4" width="10" height="8" rx="1.5" fill="#B0BEC5" />
        </g>
        {/* WiFi arcs */}
        <path d="M50,80 Q72,66 94,80" fill="none" stroke="#42A5F5" strokeWidth="2" strokeLinecap="round" />
        <path d="M38,96 Q72,76 106,96" fill="none" stroke="#42A5F5" strokeWidth="1.5" strokeLinecap="round" opacity="0.7" />
        <path d="M26,112 Q72,86 118,112" fill="none" stroke="#42A5F5" strokeWidth="1" strokeLinecap="round" opacity="0.45" />
        <circle cx="72" cy="80" r="5" fill="#1565C0" />
        <line x1="72" y1="117" x2="72" y2="160" stroke="rgba(21,101,192,0.3)" strokeWidth="1" strokeDasharray="4 7" />
      </g>

      {/* ── LEFT EDGE: HMI Control Panel ── */}
      <g transform="translate(-2,300)" opacity="0.52">
        <rect x="0" y="0" width="200" height="270" rx="10" fill="rgba(144,164,174,0.48)" stroke="#78909C" strokeWidth="1.2" />
        <rect x="12" y="12" width="176" height="118" rx="5" fill="rgba(30,40,45,0.88)" />
        {/* Screen data */}
        <line x1="20" y1="36" x2="182" y2="36" stroke="#66BB6A" strokeWidth="2" opacity="0.9" />
        <line x1="20" y1="52" x2="148" y2="52" stroke="#66BB6A" strokeWidth="1.2" opacity="0.6" />
        <line x1="20" y1="68" x2="162" y2="68" stroke="#42A5F5" strokeWidth="1.2" opacity="0.7" />
        {/* Waveform */}
        <polyline points="20,100 36,86 52,108 68,76 84,98 100,86 116,96 132,80 152,92 172,84"
          fill="none" stroke="#FF9800" strokeWidth="2" />
        {/* Buttons row */}
        <rect x="12" y="140" width="38" height="20" rx="4" fill="#4CAF50" opacity="0.9" />
        <rect x="56" y="140" width="38" height="20" rx="4" fill="#FF9800" opacity="0.9" />
        <rect x="100" y="140" width="38" height="20" rx="4" fill="#EF5350" opacity="0.9" />
        <rect x="144" y="140" width="38" height="20" rx="4" fill="#42A5F5" opacity="0.9" />
        {/* Status lights */}
        {[20, 44, 68, 92, 116, 140, 164].map((x, i) => (
          <circle key={x} cx={x} cy={178} r={7}
            fill={['#4CAF50', '#4CAF50', '#FF9800', '#4CAF50', '#42A5F5', '#4CAF50', '#FF9800'][i]} />
        ))}
        {/* Dial */}
        <circle cx="50" cy="228" r="22" fill="rgba(84,110,122,0.9)" stroke="#546E7A" strokeWidth="1.5" />
        <line x1="50" y1="206" x2="50" y2="215" stroke="#fff" strokeWidth="3" strokeLinecap="round" />
        {/* Vent */}
        <line x1="12" y1="255" x2="188" y2="255" stroke="#78909C" strokeWidth="1" opacity="0.5" />
        <line x1="12" y1="263" x2="188" y2="263" stroke="#78909C" strokeWidth="1" opacity="0.4" />
      </g>
      {/* Panel IoT line */}
      <line x1="198" y1="435" x2="320" y2="435" stroke="#42A5F5" strokeWidth="1.2" strokeDasharray="5 9" opacity="0.38" />
      <circle cx="320" cy="435" r="5" fill="#42A5F5" opacity="0.4" />
      <g transform="translate(320,435)" opacity="0.36">
        <circle r="10" fill="none" stroke="#42A5F5" strokeWidth="1.5" />
        <circle r="4" fill="#42A5F5" />
        <circle r="18" fill="none" stroke="#42A5F5" strokeWidth="0.6" strokeDasharray="3 4" />
      </g>

      {/* ── RIGHT EDGE: Robotic Arm ── */}
      <g opacity="0.52">
        {/* Base */}
        <rect x="1278" y="620" width="162" height="28" rx="5" fill="#607D8B" />
        <rect x="1302" y="598" width="114" height="28" rx="4" fill="#78909C" />
        {/* Base joint */}
        <circle cx="1359" cy="598" r="22" fill="#546E7A" stroke="#455A64" strokeWidth="2" />
        <circle cx="1359" cy="598" r="9" fill="#78909C" />
        {/* Lower arm */}
        <rect x="1349" y="440" width="20" height="164" rx="7" fill="#90A4AE" stroke="#78909C" strokeWidth="1.2" />
        <circle cx="1359" cy="455" r="6" fill="#FF9800" opacity="0.9" />
        {/* Mid joint */}
        <circle cx="1359" cy="440" r="17" fill="#546E7A" stroke="#455A64" strokeWidth="2" />
        <circle cx="1359" cy="440" r="7" fill="#78909C" />
        {/* Upper arm rotated */}
        <g transform="translate(1359,440) rotate(-38)">
          <rect x="-10" y="-148" width="20" height="152" rx="7" fill="#B0BEC5" stroke="#90A4AE" strokeWidth="1.2" />
          <circle cx="0" cy="-148" r="14" fill="#546E7A" stroke="#455A64" strokeWidth="1.5" />
          <circle cx="0" cy="-148" r="6" fill="#78909C" />
          {/* Forearm */}
          <g transform="translate(0,-148) rotate(22)">
            <rect x="-8" y="-108" width="16" height="112" rx="6" fill="#CFD8DC" stroke="#90A4AE" strokeWidth="1" />
            <circle cx="0" cy="-108" r="12" fill="#546E7A" stroke="#455A64" strokeWidth="1.5" />
            {/* Gripper */}
            <rect x="-22" y="-128" width="11" height="30" rx="4" fill="#607D8B" />
            <rect x="11" y="-126" width="11" height="28" rx="4" fill="#607D8B" />
            <rect x="-22" y="-138" width="11" height="12" rx="3" fill="#455A64" />
            <rect x="11" y="-136" width="11" height="12" rx="3" fill="#455A64" />
            <circle cx="-10" cy="-120" r="4" fill="#42A5F5" opacity="0.9" />
            <circle cx="16" cy="-120" r="4" fill="#42A5F5" opacity="0.9" />
          </g>
        </g>
        {/* Arm IoT line */}
        <line x1="1280" y1="500" x2="1150" y2="500" stroke="#42A5F5" strokeWidth="1.2" strokeDasharray="5 9" opacity="0.38" />
        <circle cx="1150" cy="500" r="5" fill="#42A5F5" opacity="0.4" />
        <g transform="translate(1150,500)" opacity="0.36">
          <circle r="10" fill="none" stroke="#42A5F5" strokeWidth="1.5" />
          <circle r="4" fill="#42A5F5" />
          <circle r="18" fill="none" stroke="#42A5F5" strokeWidth="0.6" strokeDasharray="3 4" />
        </g>
      </g>

      {/* ── BOTTOM: Conveyor Belt (full width) ── */}
      <g transform="translate(60,798)" opacity="0.52">
        {/* Left roller */}
        <circle cx="0" cy="36" r="36" fill="#607D8B" stroke="#546E7A" strokeWidth="2" />
        <circle cx="0" cy="36" r="20" fill="#78909C" />
        <circle cx="0" cy="36" r="8" fill="#90A4AE" />
        <line x1="0" y1="16" x2="0" y2="56" stroke="#546E7A" strokeWidth="2" />
        <line x1="-20" y1="36" x2="20" y2="36" stroke="#546E7A" strokeWidth="2" />
        {/* Right roller */}
        <circle cx="1320" cy="36" r="36" fill="#607D8B" stroke="#546E7A" strokeWidth="2" />
        <circle cx="1320" cy="36" r="20" fill="#78909C" />
        <circle cx="1320" cy="36" r="8" fill="#90A4AE" />
        <line x1="1320" y1="16" x2="1320" y2="56" stroke="#546E7A" strokeWidth="2" />
        <line x1="1300" y1="36" x2="1340" y2="36" stroke="#546E7A" strokeWidth="2" />
        {/* Belt top */}
        <rect x="0" y="0" width="1320" height="16" fill="#546E7A" rx="3" />
        {/* Belt ribbing */}
        {Array.from({ length: 33 }, (_, i) => (i + 1) * 40).map((x) => (
          <line key={x} x1={x} y1="0" x2={x} y2="16" stroke="#78909C" strokeWidth="1.8" opacity="0.65" />
        ))}
        {/* Belt bottom */}
        <rect x="0" y="56" width="1320" height="14" fill="#455A64" rx="3" />
        {/* Products */}
        {[80, 240, 420, 600, 780, 960, 1140].map((x, i) => {
          const colors = ['#FF9800', '#42A5F5', '#66BB6A', '#FF9800', '#42A5F5', '#66BB6A', '#FF9800'];
          return (
            <g key={x}>
              <rect x={x} y={-34} width={60} height={36} rx="4" fill={colors[i]} opacity="0.88" />
              {[7, 14, 20, 28, 36, 44, 50].map((bx) => (
                <line key={bx} x1={x + bx} y1={-30} x2={x + bx} y2={-6}
                  stroke="#fff" strokeWidth={bx % 14 === 0 ? 2 : 1} opacity="0.75" />
              ))}
            </g>
          );
        })}
      </g>

      {/* ── BOTTOM-RIGHT: Small gear ── */}
      <g opacity="0.38">
        <Gear cx={1390} cy={710} r={38} spinClass="gl-gear-sm" color="#90A4AE" />
      </g>

      {/* ── BOTTOM-LEFT: IoT Sensor ── */}
      <g transform="translate(60,700)" opacity="0.45">
        <rect x="-30" y="-34" width="60" height="68" rx="7" fill="#78909C" stroke="#546E7A" strokeWidth="1.2" />
        <rect x="-20" y="-26" width="40" height="32" rx="3" fill="rgba(30,40,45,0.88)" />
        <line x1="-14" y1="-18" x2="14" y2="-18" stroke="#66BB6A" strokeWidth="2" opacity="0.85" />
        <line x1="-14" y1="-10" x2="8" y2="-10" stroke="#42A5F5" strokeWidth="1.2" opacity="0.7" />
        <line x1="-14" y1="-2" x2="10" y2="-2" stroke="#FF9800" strokeWidth="1.2" opacity="0.7" />
        <circle cx="0" cy="20" r="8" fill="#4CAF50" />
        {/* Antenna */}
        <line x1="0" y1="-34" x2="0" y2="-58" stroke="#78909C" strokeWidth="3" strokeLinecap="round" />
        <circle cx="0" cy="-62" r="5.5" fill="#607D8B" />
        <path d="M-14,-46 Q0,-54 14,-46" fill="none" stroke="#42A5F5" strokeWidth="2" strokeLinecap="round" opacity="0.75" />
        <path d="M-22,-58 Q0,-68 22,-58" fill="none" stroke="#42A5F5" strokeWidth="1.2" strokeLinecap="round" opacity="0.45" />
      </g>

      {/* Tech accent lines */}
      <line x1="0" y1="200" x2="260" y2="200" stroke="rgba(46,125,50,0.18)" strokeWidth="1" strokeDasharray="5 10" />
      <circle cx="260" cy="200" r="5" fill="rgba(46,125,50,0.35)" />
      <line x1="1180" y1="680" x2="1440" y2="680" stroke="rgba(21,101,192,0.15)" strokeWidth="1" strokeDasharray="5 10" />
      <circle cx="1180" cy="680" r="5" fill="rgba(21,101,192,0.3)" />
    </svg>
  );
}

/* ─── Floating particles config ───────────────────────────────── */
const PARTICLES = [
  { l: '12%', t: '25%', s: 7, c: 'rgba(46,125,50,0.42)', d: '0s', dr: '4s' },
  { l: '85%', t: '62%', s: 6, c: 'rgba(21,101,192,0.35)', d: '1.3s', dr: '5s' },
  { l: '20%', t: '74%', s: 5, c: 'rgba(46,125,50,0.28)', d: '2.1s', dr: '3.5s' },
  { l: '76%', t: '17%', s: 6, c: 'rgba(0,172,193,0.32)', d: '0.6s', dr: '4.5s' },
  { l: '90%', t: '40%', s: 4, c: 'rgba(46,125,50,0.35)', d: '3s', dr: '5.5s' },
  { l: '5%', t: '50%', s: 4, c: 'rgba(21,101,192,0.28)', d: '1.8s', dr: '4.2s' },
  { l: '55%', t: '88%', s: 5, c: 'rgba(46,125,50,0.30)', d: '2.8s', dr: '4s' },
];

/* ─── Main Component ─────────────────────────────────────────── */
const Login = () => {
  const [isHRMode, setIsHRMode] = useState(false);
  const [employeeId, setEmployeeId] = useState('');
  const [formData, setFormData] = useState({ username: '', password: '' });
  const [isLoading, setIsLoading] = useState(false);
  const [showForceLogin, setShowForceLogin] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const { user, login, loginEmployee } = useAuth();

  if (user) return <Navigate to="/dashboard" replace />;

  /* ── Auth handlers (original logic, untouched) ── */
  const handleEmployeeLogin = async (e) => {
    e.preventDefault();
    if (!employeeId.trim()) { toast.error('Please enter your Employee ID'); return; }
    setIsLoading(true);
    try {
      const result = await loginEmployee(employeeId.trim());
      if (!result.success) toast.error(result.error || 'Employee not found');
    } catch (error) {
      toast.error(error.message || 'Login failed');
    } finally {
      setIsLoading(false);
    }
  };

  const handleHRLogin = async (e, forceLogin = false) => {
    e.preventDefault();
    setIsLoading(true);
    setShowForceLogin(false);
    try {
      const result = await login({
        empId: formData.username,
        password: formData.password,
        force_login: forceLogin,
      });
      if (!result.success && result.already_logged_in) {
        setShowForceLogin(true);
        toast.warning('This account is already logged in on another device');
      }
    } catch (error) {
      if (error.already_logged_in) {
        setShowForceLogin(true);
        toast.warning('This account is already logged in on another device');
      } else {
        toast.error(error.message || 'Login failed');
      }
    } finally {
      setIsLoading(false);
    }
  };

  const handleForceLogin = (e) => handleHRLogin(e, true);
  const handleChange = (e) => {
    setFormData({ ...formData, [e.target.name]: e.target.value });
    setShowForceLogin(false);
  };

  return (
    <>
      <style>{GL_STYLES}</style>

      {/* ── Outer wrapper ── */}
      <div style={{
        minHeight: '100vh', display: 'flex', flexDirection: 'column',
        alignItems: 'center', justifyContent: 'center',
        position: 'relative', overflow: 'hidden',
        fontFamily: "'DM Sans',-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif",
        padding: '28px 16px',
        background: 'linear-gradient(145deg,#EBF5FF 0%,#ECF6EE 45%,#EFF7FB 100%)',
      }}>

        {/* Layer 1 — Background photo (blurred & brightened) */}
        <div style={{
          position: 'absolute', inset: 0,
          backgroundImage: "url('/10537850.jpg')",
          backgroundSize: 'cover', backgroundPosition: 'center',
          filter: 'blur(5px) brightness(1.18) saturate(0.85)',
          transform: 'scale(1.07)',
          zIndex: 0,
        }} />

        {/* Layer 2 — Light colour wash to keep theme bright */}
        <div style={{
          position: 'absolute', inset: 0,
          background: 'rgba(235,248,255,0.58)',
          zIndex: 1,
        }} />

        {/* Layer 3 — White radial fog in centre for card readability */}
        <div style={{
          position: 'absolute', inset: 0,
          background: 'radial-gradient(ellipse 55% 65% at center, rgba(255,255,255,0.50) 0%, transparent 70%)',
          zIndex: 2,
        }} />

        {/* Layer 4 — Blueprint grid + machinery SVG illustration */}
        <MachineryBackground />

        {/* Layer 5 — Glow orbs */}
        {[
          { w: 420, h: 420, bg: 'radial-gradient(circle,rgba(46,125,50,0.22),transparent 68%)', b: -120, l: -80, d: '0s' },
          { w: 340, h: 340, bg: 'radial-gradient(circle,rgba(21,101,192,0.18),transparent 68%)', t: -90, r: -60, d: '2s' },
          { w: 240, h: 240, bg: 'radial-gradient(circle,rgba(0,172,193,0.15),transparent 68%)', t: '42%', r: '4%', d: '3.5s' },
        ].map((o, i) => (
          <div key={i} style={{
            position: 'absolute', borderRadius: '50%', pointerEvents: 'none',
            animation: 'gl-pulse 5s ease-in-out infinite alternate',
            animationDelay: o.d, zIndex: 4,
            width: o.w, height: o.h, background: o.bg,
            bottom: o.b, left: o.l, top: o.t, right: o.r,
          }} />
        ))}

        {/* Layer 6 — Floating particles */}
        {PARTICLES.map((p, i) => (
          <div key={i} style={{
            position: 'absolute', left: p.l, top: p.t,
            width: p.s, height: p.s, borderRadius: '50%', background: p.c,
            animation: `gl-float ${p.dr} ease-in-out infinite`,
            animationDelay: p.d, pointerEvents: 'none', zIndex: 5,
          }} />
        ))}

        {/* ── Brand header ── */}
        <div className="gl-brand" style={{
          display: 'flex',
          justifyContent: 'center',
          marginBottom: 28,
          position: 'relative',
          zIndex: 10,
        }}>
          <div style={{
            padding: '0px 24px', // Tighter padding so the logo fills the space
            borderRadius: 16,
            background: 'rgba(255, 255, 255, 0.75)', // Whiter glass for maximum readability
            backdropFilter: 'blur(12px)',
            WebkitBackdropFilter: 'blur(12px)',
            border: '1px solid rgba(255, 255, 255, 0.8)',
            boxShadow: '0 8px 32px rgba(0, 0, 0, 0.1)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            minHeight: 75, // Gives the pill a consistent, solid height
            overflow: 'hidden' // Keeps the scaled image from breaking the rounded corners
          }}>
            <img
              src="/logo.png"
              alt="GreenLine Automation"
              style={{
                width: 240, // 🎯 Defining width instead of height is much better for this logo
                height: 'auto',
                maxHeight: 120,
                objectFit: 'contain',
                transform: 'scale(1.4)', // 🚀 THE FIX: Magnifies the logo to bypass invisible PNG padding
                opacity: 1
              }}
            />
          </div>
        </div>

        {/* ── Login Card ── */}
        <div className="gl-card-float" style={{
          width: '100%', maxWidth: 432,
          background: 'rgba(255,255,255,0.93)',
          backdropFilter: 'blur(28px)',
          WebkitBackdropFilter: 'blur(28px)',
          borderRadius: 28,
          border: '1.5px solid rgba(255,255,255,1)',
          boxShadow: '0 24px 64px rgba(0,0,0,0.12),0 8px 24px rgba(46,125,50,0.10),inset 0 1px 0 #fff',
          padding: '36px 40px',
          position: 'relative', zIndex: 10, boxSizing: 'border-box',
        }}>

          {/* Client logo area */}
          <div style={{
            textAlign: 'center', marginBottom: 20,
            padding: '10px 14px',
            background: 'linear-gradient(135deg,rgba(46,125,50,0.07),rgba(21,101,192,0.04))',
            borderRadius: 12, border: '1px solid rgba(46,125,50,0.13)',
          }}>
            {/*
              Replace the placeholder below with your actual logo:
              <img src="/Client_logo.png" alt="VES Process Perfect"
                style={{ height: 70, objectFit: 'contain',
                         mixBlendMode: 'multiply', filter: 'brightness(0.95)' }}/>
            */}
            <div style={{ fontSize: '.8rem', color: '#166534', fontWeight: 700, letterSpacing: '.9px', textTransform: 'uppercase' }}>
              VES Process Perfect
            </div>
            <div style={{ fontSize: '.72rem', color: '#475569', marginTop: 2 }}>
              Enterprise HR Management System
            </div>
          </div>

          {/* Welcome */}
          <div style={{ textAlign: 'center', marginBottom: 24 }}>
            <h2 style={{
              margin: '0 0 5px', fontSize: '1.5rem', color: '#0F172A',
              fontWeight: 700, fontFamily: "'Outfit',sans-serif",
            }}>
              Welcome Back
            </h2>
            <p style={{ margin: 0, color: '#64748B', fontSize: '.88rem' }}>
              Sign in to access your workspace
            </p>
          </div>

          {/* Mode toggle */}
          <div style={{
            display: 'flex', gap: 6,
            background: 'rgba(0,0,0,0.06)',
            padding: 5, borderRadius: 13, marginBottom: 24,
          }}>
            {[
              { id: 'emp', label: 'Employee', icon: <UserIcon />, active: !isHRMode },
              { id: 'hr', label: 'HR Portal', icon: <BriefcaseIcon />, active: isHRMode },
            ].map(({ id, label, icon, active }) => (
              <button
                key={id}
                type="button"
                className={active ? 'gl-tab-active' : ''}
                onClick={() => { setIsHRMode(id === 'hr'); setShowForceLogin(false); }}
                style={{
                  flex: 1, padding: '11px 8px',
                  border: 'none', borderRadius: 9,
                  cursor: 'pointer', fontSize: '.84rem', fontWeight: 600,
                  transition: 'all .28s', background: 'transparent', color: '#64748B',
                  fontFamily: "'DM Sans',sans-serif",
                  display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 7,
                }}
              >
                {icon}{label}
              </button>
            ))}
          </div>

          {/* ── Employee form ── */}
          {!isHRMode && (
            <form onSubmit={handleEmployeeLogin}>
              <div style={{ marginBottom: 20 }}>
                <label style={S.label}>Employee ID</label>
                <input
                  type="text" required value={employeeId}
                  onChange={(e) => setEmployeeId(e.target.value)}
                  placeholder="Enter your employee ID"
                  className="gl-input" style={S.input}
                />
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: '.75rem', color: '#6B8A75', marginTop: 7 }}>
                  <span style={{ background: '#DCFCE7', color: '#166534', padding: '2px 7px', borderRadius: 5, fontSize: '.68rem', fontWeight: 700, flexShrink: 0 }}>i</span>
                  Enter your employee ID to access your dashboard
                </div>
              </div>
              <button type="submit" disabled={isLoading} className="gl-btn-primary" style={S.btnPrimary}>
                {isLoading ? <SpinnerIcon /> : <><span>Access Dashboard</span><ArrowIcon /></>}
              </button>
            </form>
          )}

          {/* ── HR form ── */}
          {isHRMode && (
            <form onSubmit={handleHRLogin}>
              <div style={{ marginBottom: 17 }}>
                <label style={S.label}>Username</label>
                <input
                  name="username" type="text" required
                  value={formData.username} onChange={handleChange}
                  placeholder="Enter HR username"
                  className="gl-input" style={S.input}
                />
              </div>

              <div style={{ marginBottom: 24 }}>
                <label style={S.label}>Password</label>
                <div style={{ position: 'relative' }}>
                  <input
                    name="password" type={showPassword ? 'text' : 'password'} required
                    value={formData.password} onChange={handleChange}
                    placeholder="Enter your password"
                    className="gl-input" style={{ ...S.input, paddingRight: 46 }}
                  />
                  <button
                    type="button"
                    className="gl-pw-btn"
                    onClick={() => setShowPassword(!showPassword)}
                    style={{
                      position: 'absolute', right: 13, top: '50%', transform: 'translateY(-50%)',
                      background: 'none', border: 'none', cursor: 'pointer',
                      color: '#94A3B8', padding: 0, display: 'flex', alignItems: 'center',
                      transition: 'color .2s',
                    }}
                  >
                    <EyeIcon slash={showPassword} />
                  </button>
                </div>
              </div>

              <button type="submit" disabled={isLoading} className="gl-btn-primary" style={S.btnPrimary}>
                {isLoading ? <SpinnerIcon /> : <><span>Sign in as HR</span><ArrowIcon /></>}
              </button>

              {/* Force login */}
              {showForceLogin && (
                <div className="gl-force-in" style={{
                  marginTop: 16, padding: '13px 15px',
                  background: 'rgba(251,191,36,0.09)',
                  borderLeft: '3px solid #F59E0B', borderRadius: 8,
                }}>
                  <p style={{ margin: '0 0 9px', fontSize: '.79rem', color: '#92400E', lineHeight: 1.5 }}>
                    This account is already active on another device.
                    Force login to disconnect that session.
                  </p>
                  <button
                    type="button" onClick={handleForceLogin} disabled={isLoading}
                    className="gl-force-btn"
                    style={{
                      width: '100%', padding: 10, background: 'transparent',
                      border: '1.5px solid #F59E0B', color: '#B45309', borderRadius: 8,
                      fontSize: '.81rem', fontWeight: 600, cursor: 'pointer',
                      transition: 'background .22s', fontFamily: "'DM Sans',sans-serif",
                    }}
                  >
                    {isLoading ? 'Logging in…' : 'Logout Other Device & Login'}
                  </button>
                </div>
              )}
            </form>
          )}
        </div>

        {/* ── Footer ── */}
        <div style={{
          fontSize: '.71rem', color: 'rgba(255,255,255,0.75)',
          marginTop: 18, zIndex: 10, textAlign: 'center',
          letterSpacing: '.2px', display: 'flex', alignItems: 'center',
          gap: 6, justifyContent: 'center',
          textShadow: '0 1px 6px rgba(0,0,0,0.3)',
        }}>
          <span className="gl-status-dot" style={{
            width: 6, height: 6, borderRadius: '50%',
            background: '#22C55E', display: 'inline-block', flexShrink: 0,
          }} />
          Powered by GreenLine Automation &nbsp;·&nbsp; Industry 4.0 Platform
        </div>

        <div style={{ display: 'flex', gap: 7, justifyContent: 'center', marginTop: 9, zIndex: 10, flexWrap: 'wrap' }}>
          {['Smart Factory', 'Industrial IoT', 'AI Monitoring', 'Cloud Connected'].map((tag) => (
            <span key={tag} style={{
              fontSize: '.67rem',
              background: 'rgba(255,255,255,0.78)',
              border: '1px solid rgba(46,125,50,0.2)',
              color: '#166534', padding: '4px 10px',
              borderRadius: 20, fontWeight: 600, letterSpacing: '.2px',
            }}>
              {tag}
            </span>
          ))}
        </div>

      </div>
    </>
  );
};

export default Login;