import Link from "next/link";
import { AudioWaveform } from "lucide-react";

export function Brand() {
  return <Link href="/" className="brand"><span className="brand-mark"><AudioWaveform size={21} strokeWidth={2.4} /></span>
    <span>QuantEngine<span className="brand-ai">AI</span></span></Link>;
}
