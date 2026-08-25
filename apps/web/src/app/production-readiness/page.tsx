"use client";

import { FormEvent, useState } from "react";
import { ScaleNav } from "@/components/scale-nav";
import { api, isPilotDevAuthEnabled } from "@/lib/pilot-api";

type Attestation = { id:string; environment:string; integration_kind:string; provider_name:string; state:string; config_fingerprint:string; evidence_ref:string; verified_at:string; expires_at:string|null };
type Snapshot = { environment:string; identity_ready:boolean; routing_ready:boolean; payments_ready:boolean; storage_ready:boolean; observability_ready:boolean; active_corridors:number; active_policy_jurisdictions:number; reviewed_policy_packs:number; open_critical_operation_items:number; open_critical_safety_incidents:number; running_field_pilots:number; production_ready:boolean; blockers:string[]; created_at:string };

export default function ProductionReadinessPage() {
  const [subject,setSubject]=useState("production-admin");
  const [attestations,setAttestations]=useState<Attestation[]>([]);
  const [snapshot,setSnapshot]=useState<Snapshot|null>(null);
  const [error,setError]=useState<string|null>(null);
  const devAuth=isPilotDevAuthEnabled();
  async function load(event?:FormEvent){ event?.preventDefault(); setError(null); try { const [a,s]=await Promise.all([api<Attestation[]>("/v1/admin/production-readiness/attestations",{},subject),api<Snapshot|null>("/v1/admin/production-readiness/snapshots/latest",{},subject)]); setAttestations(a); setSnapshot(s); } catch(e){ setError(e instanceof Error?e.message:"Production readiness unavailable."); } }
  async function capture(){ setError(null); try { setSnapshot(await api<Snapshot>("/v1/admin/production-readiness/snapshots",{method:"POST"},subject)); } catch(e){ setError(e instanceof Error?e.message:"Snapshot failed."); } }
  return <div className="min-h-screen"><ScaleNav/><main className="ng-shell py-10"><p className="ng-kicker">Production integration</p><h1 className="ng-display mt-3 text-4xl sm:text-6xl">Prove providers are configured before field execution.</h1><p className="mt-4 max-w-3xl text-[var(--ng-muted)]">Attestations store provider name, a one-way configuration fingerprint and non-secret evidence references. Secrets and credentials never belong in this surface.</p>
  <form onSubmit={load} className="ng-panel mt-8 flex flex-wrap items-end gap-4 p-5"><label className="min-w-64 flex-1 text-sm font-semibold">Admin subject<input className="ng-field mt-2 font-normal" value={subject} onChange={e=>setSubject(e.target.value)}/></label><button disabled={!devAuth} className="ng-button">Load readiness</button><button type="button" disabled={!devAuth} onClick={()=>void capture()} className="ng-button-secondary">Capture snapshot</button></form>
  {snapshot?<section className="mt-8"><div className="ng-panel p-6"><p className="text-xs font-bold uppercase tracking-wider">{snapshot.production_ready?"Production-ready evidence":"Blocked"}</p><h2 className="mt-2 text-2xl font-black">{snapshot.environment}</h2><p className="mt-3 text-sm">Providers: identity {String(snapshot.identity_ready)} · routing {String(snapshot.routing_ready)} · payments {String(snapshot.payments_ready)} · storage {String(snapshot.storage_ready)} · observability {String(snapshot.observability_ready)}</p><p className="mt-2 text-sm">Active corridors {snapshot.active_corridors} · reviewed policy packs {snapshot.reviewed_policy_packs} · running field pilots {snapshot.running_field_pilots}</p>{snapshot.blockers.length?<ul className="mt-4 list-disc pl-5 text-sm">{snapshot.blockers.map(b=><li key={b}>{b.replaceAll("_"," ")}</li>)}</ul>:null}</div></section>:null}
  <section className="ng-panel mt-8 p-6"><h2 className="text-xl font-black">Latest integration attestations</h2><div className="mt-4 grid gap-3">{attestations.map(a=><article key={a.id} className="rounded-xl border border-[var(--ng-border)] p-4"><p className="font-bold">{a.integration_kind} · {a.provider_name}</p><p className="text-sm text-[var(--ng-muted)]">{a.state} · evidence {a.evidence_ref}</p></article>)}{!attestations.length?<p className="text-sm text-[var(--ng-muted)]">No attestations loaded.</p>:null}</div></section>{error?<p role="alert" className="mt-5 font-semibold">{error}</p>:null}</main></div>;
}
