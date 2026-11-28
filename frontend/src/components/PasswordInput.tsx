import { useState } from "react";
import { Eye, EyeOff } from "lucide-react";

interface PasswordInputProps {
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder: string;
  autoComplete: "current-password" | "new-password";
  minLength?: number;
  disabled?: boolean;
  hint?: string;
}

export function PasswordInput({
  label,
  value,
  onChange,
  placeholder,
  autoComplete,
  minLength,
  disabled = false,
  hint,
}: PasswordInputProps) {
  const [visible, setVisible] = useState(false);

  return (
    <label className="block space-y-2">
      <span className="text-sm font-medium text-slate-200">{label}</span>
      <div className="relative">
        <input
          type={visible ? "text" : "password"}
          required
          minLength={minLength}
          autoComplete={autoComplete}
          disabled={disabled}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
          className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 pl-4 pr-12 text-base text-white placeholder:text-slate-500 focus:border-violet-400 focus:outline-none disabled:opacity-60"
        />
        <button
          type="button"
          onClick={() => setVisible((prev) => !prev)}
          disabled={disabled}
          aria-label={visible ? "Hide password" : "Show password"}
          className="absolute inset-y-0 right-1 my-auto flex h-10 w-10 items-center justify-center rounded-lg text-slate-400 transition hover:bg-navy-800 hover:text-violet-200 disabled:opacity-50"
        >
          {visible ? (
            <EyeOff className="h-4 w-4" aria-hidden="true" />
          ) : (
            <Eye className="h-4 w-4" aria-hidden="true" />
          )}
        </button>
      </div>
      {hint && <p className="text-xs text-slate-400">{hint}</p>}
    </label>
  );
}
