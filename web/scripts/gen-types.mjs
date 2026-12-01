import { mkdirSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import {
  PROCESS_TYPES,
  TYPES,
  processTypesText,
  typesText,
} from "./types-lib.mjs";

writeFileSync(TYPES, await typesText());
console.log("wrote src/decision/types.ts");
mkdirSync(dirname(PROCESS_TYPES), { recursive: true });
writeFileSync(PROCESS_TYPES, await processTypesText());
console.log("wrote src/process/types.ts");
