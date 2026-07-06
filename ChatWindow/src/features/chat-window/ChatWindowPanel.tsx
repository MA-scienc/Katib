import React, { useState, useRef } from 'react';
import ReactMarkdown from 'react-markdown';
import { Upload, FileAudio, Play, Download, NotebookPen } from 'lucide-react';
import {
  uploadAndGenerateNotes,
  uploadAndTranscribe,
} from '../../services/api/chatClient';

export default function ChatWindowPanel() {
  const [file, setFile] = useState<File | null>(null);
  const [transcription, setTranscription] = useState<string>('');
  const [notes, setNotes] = useState<string>('');
  const [statusMsg, setStatusMsg] = useState<string>('');
  const [isProcessing, setIsProcessing] = useState(false);
  const [isFinished, setIsFinished] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      setFile(e.target.files[0]);
      setTranscription('');
      setNotes('');
      setStatusMsg('');
      setError(null);
      setIsFinished(false);
    }
  };

  const handleUploadClick = () => {
    fileInputRef.current?.click();
  };

  const handleTranscribe = async () => {
    if (!file) return;
    
    setIsProcessing(true);
    setIsFinished(false);
    setTranscription('');
    setNotes('');
    setStatusMsg('');
    setError(null);

    await uploadAndTranscribe(
      file,
      (chunk) => {
        setTranscription((prev) => prev + chunk.replace(/\\n/g, '\n'));
      },
      (status) => {
        setStatusMsg(status);
        if (status.toLowerCase().includes('error')) {
          setError(status);
        }
      },
      (err) => {
        setError(err);
        setIsProcessing(false);
      },
      () => {
        setIsProcessing(false);
        setIsFinished(true);
      }
    );
  };

  const handleGenerateNotes = async () => {
    if (!file) return;

    setIsProcessing(true);
    setIsFinished(false);
    setNotes('');
    setStatusMsg('');
    setError(null);

    await uploadAndGenerateNotes(
      file,
      setStatusMsg,
      setTranscription,
      setNotes,
      (err) => {
        setError(err);
        setIsProcessing(false);
      },
      () => {
        setIsProcessing(false);
        setIsFinished(true);
      },
    );
  };

  const handleDownload = () => {
    if (!transcription) return;
    const blob = new Blob([transcription], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `transcription_${file ? file.name : 'audio'}.txt`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  const handleNotesDownload = () => {
    if (!notes) return;
    const blob = new Blob([notes], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `notes_${file ? file.name.replace(/\.[^.]+$/, '') : 'audio'}.md`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  return (
    <div className="flex flex-col h-full max-w-4xl mx-auto p-4 bg-gray-50 rounded-xl overflow-hidden shadow-sm">
      <header className="mb-4 pb-4 border-b">
        <h1 className="text-2xl font-bold text-gray-800">Katib Lesson Notes</h1>
        <p className="text-sm text-gray-600 mt-1">
          Transcribe audio or generate anchored Roman-Urdu lesson notes.
        </p>
      </header>

      <div className="bg-white p-4 rounded-lg shadow flex flex-wrap items-center gap-4 mb-4">
        <input 
          type="file" 
          accept="audio/*" 
          className="hidden" 
          ref={fileInputRef} 
          onChange={handleFileChange} 
        />
        
        <button 
          onClick={handleUploadClick}
          className="flex items-center px-4 py-2 border rounded-md hover:bg-gray-100 text-gray-700 bg-white"
          disabled={isProcessing}
        >
          <Upload size={18} className="mr-2" />
          {file ? file.name : 'Select Audio File'}
        </button>

        <button 
          onClick={handleTranscribe}
          className={`flex items-center px-6 py-2 rounded-md font-medium text-white transition-colors
            ${!file || isProcessing ? 'bg-blue-300 cursor-not-allowed' : 'bg-blue-600 hover:bg-blue-700'}`}
          disabled={!file || isProcessing}
        >
          <Play size={18} className="mr-2" />
          {isProcessing ? 'Processing...' : 'Transcribe'}
        </button>

        <button
          onClick={handleGenerateNotes}
          className={`flex items-center px-6 py-2 rounded-md font-medium text-white transition-colors
            ${!file || isProcessing ? 'bg-indigo-300 cursor-not-allowed' : 'bg-indigo-600 hover:bg-indigo-700'}`}
          disabled={!file || isProcessing}
        >
          <NotebookPen size={18} className="mr-2" />
          Generate Notes
        </button>

        {transcription && !notes && !isProcessing && (
          <button 
            onClick={handleDownload}
            className="flex items-center px-4 py-2 ml-auto rounded-md font-medium text-green-700 bg-green-100 hover:bg-green-200 transition-colors"
          >
            <Download size={18} className="mr-2" />
            Download Text
          </button>
        )}
      </div>

      {error && (
        <div className="mb-4 p-4 bg-red-100 text-red-700 rounded-lg">
          <strong>Error: </strong> {error}
        </div>
      )}

      {isProcessing && statusMsg && (
        <div className="mb-4 rounded-lg bg-blue-50 px-4 py-3 text-sm text-blue-800">
          {statusMsg}
        </div>
      )}

      <div className="flex-1 overflow-auto mb-6 space-y-4">
        {transcription ? (
          <div className="bg-white rounded-lg shadow p-6">
            <h2 className="mb-4 text-xl font-semibold text-gray-800">Transcript</h2>
            <div className="prose max-w-none">
              <ReactMarkdown>{transcription}</ReactMarkdown>
            </div>
          </div>
        ) : (
          <div className="flex min-h-64 items-center justify-center bg-white rounded-lg shadow p-6 text-gray-400 flex-col space-y-4">
            <FileAudio size={48} className="opacity-50" />
            <p>
              {isProcessing 
                ? (statusMsg || 'Processing audio...') 
                : isFinished && !error
                  ? 'Transcription finished, but no text was generated (audio might be silent or unsupported).'
                  : 'No transcription yet. Upload a file to begin.'}
            </p>
          </div>
        )}

        {notes && (
          <div className="bg-white rounded-lg shadow p-6">
            <div className="mb-4 flex items-center justify-between gap-4">
              <h2 className="text-xl font-semibold text-gray-800">Lesson Notes</h2>
              <button
                onClick={handleNotesDownload}
                className="flex items-center rounded-md bg-green-100 px-4 py-2 font-medium text-green-700 hover:bg-green-200"
              >
                <Download size={18} className="mr-2" />
                Download .md
              </button>
            </div>
            <div className="prose max-w-none">
              <ReactMarkdown>{notes}</ReactMarkdown>
            </div>
          </div>
        )}
      </div>

    </div>
  );
}
