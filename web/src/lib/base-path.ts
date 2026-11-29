export const BASE_PATH = process.env.NEXT_PUBLIC_BASE_PATH?.trim() ?? '';

export function withBasePath(path: string, base: string = BASE_PATH): string {
  return `${base.replace(/\/+$/, '')}${path}`;
}
