// Binary units, because that is what a disk reports. One decimal past MB: "1.4 GB"
// answers "can I upload another lecture", "1.42 GB" does not.
export function bytes(value) {
  const n = Number(value || 0);
  if (!n) return '0 MB';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  const i = Math.min(units.length - 1, Math.floor(Math.log(n) / Math.log(1024)));
  const size = n / (1024 ** i);
  return `${size >= 100 || i < 2 ? Math.round(size) : size.toFixed(1)} ${units[i]}`;
}
