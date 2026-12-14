import { useTranslation } from "react-i18next";
import { LANGS } from "../i18n";
import { cx } from "./ui";

export function PitchIcon({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
      <rect x="2" y="5" width="28" height="22" rx="3" />
      <line x1="16" y1="5" x2="16" y2="27" />
      <circle cx="16" cy="16" r="4.5" />
      <path d="M2 11h4v10H2M30 11h-4v10h4" />
    </svg>
  );
}

export function LangSwitch() {
  const { i18n } = useTranslation();
  const current = i18n.resolvedLanguage;
  return (
    <div className="flex rounded-lg bg-white/10 p-0.5 ring-1 ring-white/20" role="group" aria-label="Language">
      {LANGS.map((l) => (
        <button
          key={l}
          type="button"
          aria-pressed={current === l}
          onClick={() => i18n.changeLanguage(l)}
          className={cx(
            "rounded-md px-2.5 py-1 text-xs font-bold tracking-wide transition",
            current === l ? "bg-white text-pitch-800 shadow-sm" : "text-white/80 hover:text-white",
          )}
        >
          {l.toUpperCase()}
        </button>
      ))}
    </div>
  );
}
