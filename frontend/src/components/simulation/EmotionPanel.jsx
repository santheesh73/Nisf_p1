import EmotionBarChart from "../charts/EmotionBarChart";
import EngineBadge from "../common/EngineBadge";

export default function EmotionPanel({ emotion = {}, engine }) {
  return (
    <div className="rounded-2xl border border-slate-300/80 bg-white/60 p-4">
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-black text-[#343449]">Emotion Distribution</h3>
        {engine && <EngineBadge engine={engine} />}
      </div>
      <EmotionBarChart emotion={emotion} />
    </div>
  );
}
