export const SCHEMAS: string;
export const TYPES: string;
export function typesText(): Promise<string>;
export const PROCESS_SCHEMAS: string;
export const PROCESS_TYPES: string;
export function mergedProcessSchema(): Record<string, unknown>;
export function processTypesText(): Promise<string>;
