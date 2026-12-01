// Where dropped or picked files go (DESIGN.md workspace-process 4.1, FolderDrop), and how a
// dropped folder is read. A folder or a zip makes a project. One file replaces the file of
// the same name, or goes to the folder its kind implies, and then shows NEW.
import type { ProjectFile } from "../api";

export type Picked = { path: string; file: File };

export type DropAction =
  | { kind: "none" }
  | { kind: "zip"; file: File }
  | { kind: "folder"; files: Picked[] }
  | { kind: "file"; path: string; file: File; replaces: boolean };

const SETUP_NAMES =
  /^(twin\.yaml|process-defaults\.yaml|state\.ya?ml|process\.json|.*\.twin\.ya?ml)$/i;

/** One loose file: the same name replaces; a new name goes where its kind lives. */
export function placeFile(
  name: string,
  files: Pick<ProjectFile, "path">[],
): { path: string; replaces: boolean } {
  const same = files.find((f) => f.path.split("/").pop() === name);
  if (same) return { path: same.path, replaces: true };
  if (SETUP_NAMES.test(name)) return { path: name, replaces: false };
  if (/\.(csv|json|xlsx|xls)$/i.test(name))
    return { path: `data/${name}`, replaces: false };
  if (/\.ya?ml$/i.test(name))
    return { path: `whatifs/${name}`, replaces: false };
  return { path: name, replaces: false };
}

export function routeDrop(
  picked: Picked[],
  files: Pick<ProjectFile, "path">[] | null,
): DropAction {
  if (!picked.length) return { kind: "none" };
  if (picked.length === 1 && /\.zip$/i.test(picked[0].path))
    return { kind: "zip", file: picked[0].file };
  if (picked.length === 1 && !picked[0].path.includes("/") && files) {
    const place = placeFile(picked[0].file.name, files);
    return { kind: "file", file: picked[0].file, ...place };
  }
  return { kind: "folder", files: picked };
}

/** Files from an <input>: a folder pick carries webkitRelativePath. */
export function fromInput(list: FileList | null): Picked[] {
  return [...(list ?? [])].map((file) => ({
    path: file.webkitRelativePath || file.name,
    file,
  }));
}

type Entry = FileSystemEntry;

function readAll(dir: FileSystemDirectoryEntry): Promise<Entry[]> {
  const reader = dir.createReader();
  const out: Entry[] = [];
  return new Promise((resolve, reject) => {
    // readEntries gives at most about 100 at a time; call until it gives none.
    const next = () =>
      reader.readEntries((batch) => {
        if (!batch.length) return resolve(out);
        out.push(...batch);
        next();
      }, reject);
    next();
  });
}

async function walk(entry: Entry): Promise<Picked[]> {
  if (entry.isFile)
    return [
      {
        path: entry.fullPath.replace(/^\//, ""),
        file: await new Promise<File>((resolve, reject) =>
          (entry as FileSystemFileEntry).file(resolve, reject),
        ),
      },
    ];
  const children = await readAll(entry as FileSystemDirectoryEntry);
  return (await Promise.all(children.map(walk))).flat();
}

/** Files from a drop. Folders are walked with webkitGetAsEntry; plain files fall back. */
export async function fromDrop(data: DataTransfer): Promise<Picked[]> {
  const entries = [...data.items]
    .filter((item) => item.kind === "file")
    .map((item) => item.webkitGetAsEntry?.() ?? null);
  if (entries.length && entries.every(Boolean))
    return (await Promise.all((entries as Entry[]).map(walk))).flat();
  return fromInput(data.files);
}
