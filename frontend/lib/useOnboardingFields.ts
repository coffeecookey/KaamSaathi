// State for the four onboarding answers, prefilled from the cached profile
// when a technician comes back to edit details they already saved.
"use client";

import { useEffect, useState } from "react";
import { getProfile } from "@/lib/auth";
import type { LangTag } from "@/lib/types";

export type OnboardingFields = {
  name: string;
  setName: (value: string) => void;
  age: string;
  setAge: (value: string) => void;
  preferred: LangTag;
  setPreferred: (value: LangTag) => void;
  others: LangTag[];
  setOthers: (value: LangTag[]) => void;
};

/** Holds the onboarding answers. Prefills once `ready` is true, because the
 * cached profile is only readable after mount. */
export function useOnboardingFields(ready: boolean): OnboardingFields {
  const [name, setName] = useState("");
  const [age, setAge] = useState("");
  const [preferred, setPreferred] = useState<LangTag>("hi-Latn");
  const [others, setOthers] = useState<LangTag[]>([]);

  useEffect(() => {
    const stored = getProfile();
    if (!stored?.onboarded) return;
    setName(stored.name ?? "");
    setAge(stored.age ? String(stored.age) : "");
    if (stored.preferred_language) setPreferred(stored.preferred_language);
    setOthers(stored.other_languages);
  }, [ready]);

  return { name, setName, age, setAge, preferred, setPreferred, others, setOthers };
}
