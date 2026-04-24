export default function Home() {
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Your AI study assistant</h1>
      <p className="text-neutral-700">
        Upload textbooks, slide decks, exams, and YouTube links. Ask questions and get answers with
        citations back to the exact page or timestamp.
      </p>
      <div className="flex gap-3">
        <a href="/upload" className="px-4 py-2 rounded bg-black text-white">Upload material</a>
        <a href="/library" className="px-4 py-2 rounded border">Open library</a>
        <a href="/chat" className="px-4 py-2 rounded border">Start a chat</a>
      </div>
    </div>
  );
}
