export default function Notice({ compact }: { compact?: boolean }) {
  return (
    <p className={compact ? "text-[11px] text-slate-400" : "text-xs text-slate-400"}>
      Independent personal portfolio project. All data is <b>synthetic, modelled on public information</b>. Not affiliated with, endorsed by, or representing any company named. <a className="underline" href="/credits">Credits &amp; licences</a>.
    </p>
  );
}
