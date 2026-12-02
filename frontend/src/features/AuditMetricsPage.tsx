import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { motion } from 'framer-motion';
import { CheckCircle2, FileCheck2, ShieldAlert } from 'lucide-react';
import { nexusApi } from '@/lib/api';

export const AuditMetricsPage: React.FC = () => {
  const { data: logs = [] } = useQuery({
    queryKey: ['audit-logs'],
    queryFn: nexusApi.listAuditLogs,
  });

  const [verifyResult, setVerifyResult] = useState<{
    is_valid: boolean;
    total_records: number;
    broken_sequence_index: number | null;
    message: string;
  } | null>(null);
  const [verifying, setVerifying] = useState(false);

  const handleVerify = async () => {
    setVerifying(true);
    try {
      const res = await nexusApi.verifyAuditChain();
      setVerifyResult(res);
    } finally {
      setVerifying(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="nexus-glass rounded-2xl p-6 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <FileCheck2 className="w-5 h-5 text-cyan-400" />
            Tamper-Evident Hash-Chained Audit Log
          </h2>
          <p className="text-xs text-slate-400">
            Cryptographic SHA-256 chain linking every administrative, routing, and security event.
          </p>
        </div>

        <motion.button
          whileHover={{ scale: 1.02 }}
          whileTap={{ scale: 0.98 }}
          onClick={handleVerify}
          disabled={verifying}
          className="px-4 py-2.5 rounded-xl bg-gradient-to-r from-cyan-400 to-emerald-400 text-slate-950 font-bold text-xs flex items-center gap-2"
        >
          <CheckCircle2 className="w-4 h-4" />
          {verifying ? 'Verifying SHA-256 Chain...' : 'Verify Chain Integrity'}
        </motion.button>
      </div>

      {verifyResult && (
        <motion.div
          initial={{ opacity: 0, y: -8 }}
          animate={{ opacity: 1, y: 0 }}
          className={`p-4 rounded-2xl border flex items-center gap-3 ${
            verifyResult.is_valid
              ? 'bg-emerald-500/15 border-emerald-400/40 text-emerald-200'
              : 'bg-rose-500/15 border-rose-400/40 text-rose-200'
          }`}
        >
          {verifyResult.is_valid ? (
            <CheckCircle2 className="w-5 h-5 text-emerald-400" />
          ) : (
            <ShieldAlert className="w-5 h-5 text-rose-400" />
          )}
          <div className="text-sm font-mono">
            {verifyResult.message} ({verifyResult.total_records} records verified)
          </div>
        </motion.div>
      )}

      <div className="nexus-glass rounded-2xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-800 text-[11px] font-mono text-slate-400 uppercase bg-slate-950/60">
                <th className="py-3 px-4">Seq</th>
                <th className="py-3 px-4">Action</th>
                <th className="py-3 px-4">Actor</th>
                <th className="py-3 px-4">Resource</th>
                <th className="py-3 px-4">Current Hash</th>
                <th className="py-3 px-4">Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 text-xs font-mono">
              {logs.map((log) => (
                <tr key={log.id} className="hover:bg-slate-900/50 transition-colors">
                  <td className="py-2.5 px-4 text-cyan-400">#{log.sequence_number}</td>
                  <td className="py-2.5 px-4 text-white font-semibold">{log.action}</td>
                  <td className="py-2.5 px-4 text-slate-300">{log.actor_id.slice(0, 12)}</td>
                  <td className="py-2.5 px-4 text-slate-400">
                    {log.resource_type}:{log.resource_id.slice(0, 12)}
                  </td>
                  <td className="py-2.5 px-4 text-emerald-300/80">
                    {log.current_hash.slice(0, 16)}...
                  </td>
                  <td className="py-2.5 px-4 text-slate-500">
                    {new Date(log.created_at).toLocaleTimeString()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
