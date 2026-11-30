declare module "fingerprintjs2" {
  interface Component { key: string; value: unknown; }
  const Fingerprint2: {
    get(callback: (components: Component[]) => void): void;
    x64hash128(value: string, seed: number): string;
  };
  export default Fingerprint2;
}
