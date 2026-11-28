// Three variants of the dispatcher dashboard, switchable via ?variant=, on /prototype.
import Prototype from '@/components/Prototype';

export default async function Page({ searchParams }: { searchParams: Promise<{ variant?: string | string[] }> }) {
  const { variant } = await searchParams;
  const raw = (Array.isArray(variant) ? variant[0] : variant)?.toUpperCase();
  return <Prototype variant={raw === 'B' || raw === 'C' ? raw : 'A'} />;
}
