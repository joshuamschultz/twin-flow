// Date words of the run panel. The date part only, so no time zone moves it.
import { day } from "../projects/words";

/** "2026-12-01" → "Dec 1, 2026". */
export const dayYear = (iso: string) => `${day(iso)}, ${iso.slice(0, 4)}`;
