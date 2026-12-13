"use client";

import { Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes";
import { useEffect, useState } from "react";

export function ThemeToggle() {
  const { resolvedTheme, setTheme } = useTheme();
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);
  if (!mounted) {
    return <div className="h-9 w-9 rounded-xl border border-line" />;
  }
  const dark = resolvedTheme === "dark";
  return (
    <button
      type="button"
      className="btn-secondary h-9 w-9 p-0"
      aria-label="Toggle theme"
      onClick={() => setTheme(dark ? "light" : "dark")}
      title={dark ? "Switch to light (Reddit red)" : "Switch to dark (Monster green)"}
    >
      {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
    </button>
  );
}
