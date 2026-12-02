import { PublicKey } from "@solana/web3.js";

/** True when the string is a well-formed Solana base58 address. */
export function isSolanaAddress(value: string): boolean {
  try {
    const key = new PublicKey(value.trim());
    return PublicKey.isOnCurve(key.toBytes());
  } catch {
    return false;
  }
}

/** Short display form: 7xKX…gAsU */
export function shortAddress(value: string): string {
  const v = value.trim();
  return v.length > 10 ? `${v.slice(0, 4)}…${v.slice(-4)}` : v;
}
