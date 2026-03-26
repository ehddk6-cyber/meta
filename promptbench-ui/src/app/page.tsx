"use client";

import React, { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { 
  Wand2, Settings, Code, Activity, Server, FileJson, Copy, CheckCircle2, ChevronDown, ChevronUp, RefreshCw 
} from 'lucide-react';

export default function PromptBench() {
  const [taskDesc, setTaskDesc] = useState('파이썬으로 REST API 서버를 만드는 파이프라인 프롬프트');
  const [domain, setDomain] = useState('coding');
  const [agentic, setAgentic] = useState(false);
  const [tools, setTools] = useState('1. search_web: 인터넷 검색\n2. execute_code: 파이썬 코드 실행');
  const [multiStage, setMultiStage] = useState(true);
  const [useRag, setUseRag] = useState(true);

  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [copied, setCopied] = useState(false);

  const handleGenerate = async () => {
    setLoading(true);
    setResult(null);
    setCopied(false);
    
    try {
      // Assuming FastAPI runs on 8000
      const res = await fetch('http://localhost:8000/api/generate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          task_description: taskDesc,
          domain: domain,
          agentic: agentic,
          tools_description: agentic ? tools : "",
          multi_stage: multiStage,
          use_rag: useRag
        })
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to generate');
      }

      const data = await res.json();
      setResult(data);
    } catch (e: any) {
      alert(`Error: ${e.message}`);
    } finally {
      setLoading(false);
    }
  };

  const copyToClipboard = () => {
    if (result && result.prompt) {
      navigator.clipboard.writeText(result.prompt);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  return (
    <div className="min-h-screen bg-[#0f1115] text-white selection:bg-blue-500/30 font-sans p-6 md:p-12">
      <div className="max-w-7xl mx-auto space-y-8">
        
        {/* Header */}
        <header className="flex items-center justify-between border-b border-gray-800 pb-6">
          <div className="flex items-center space-x-4">
            <div className="p-3 bg-gradient-to-br from-blue-600 to-indigo-600 rounded-xl shadow-lg border border-white/10">
              <Wand2 className="w-8 h-8 text-white" />
            </div>
            <div>
              <h1 className="text-3xl font-bold bg-clip-text text-transparent bg-gradient-to-r from-blue-400 to-purple-400">
                PromptBench
              </h1>
              <p className="text-gray-400">DSPy Meta-Prompt Factory UI</p>
            </div>
          </div>
          <div className="flex items-center space-x-2 text-sm text-gray-500">
            <Server className="w-4 h-4" />
            <span>FastAPI Connected</span>
          </div>
        </header>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
          
          {/* Left Column: Configuration */}
          <div className="lg:col-span-4 space-y-6">
            <div className="bg-[#161922] border border-gray-800 rounded-2xl p-6 shadow-2xl">
              <h2 className="text-lg font-semibold flex items-center mb-6">
                <Settings className="w-5 h-5 mr-2 text-blue-400" /> 
                Configuration
              </h2>
              
              <div className="space-y-5">
                <div>
                  <label className="block text-sm font-medium text-gray-400 mb-2">Target Task</label>
                  <textarea 
                    rows={3}
                    className="w-full bg-[#0f1115] border border-gray-700 rounded-lg p-3 text-sm focus:ring-2 focus:ring-blue-500 focus:border-transparent outline-none transition-all placeholder-gray-600"
                    value={taskDesc}
                    onChange={(e) => setTaskDesc(e.target.value)}
                    placeholder="Describe the task you want the prompt to handle..."
                  />
                </div>

                <div>
                  <label className="block text-sm font-medium text-gray-400 mb-2">Domain</label>
                  <select 
                    className="w-full bg-[#0f1115] border border-gray-700 rounded-lg p-3 text-sm focus:ring-2 focus:ring-blue-500 outline-none"
                    value={domain}
                    onChange={(e) => setDomain(e.target.value)}
                  >
                    <option value="coding">Coding / Engineering</option>
                    <option value="marketing">Marketing / Copywriting</option>
                    <option value="business">Business / Planning</option>
                    <option value="general">General / Utility</option>
                  </select>
                </div>

                <div className="pt-4 border-t border-gray-800">
                  <div className="flex items-center justify-between mb-2">
                    <label className="text-sm font-medium text-gray-300 flex items-center">
                      <Code className="w-4 h-4 mr-2 text-purple-400" />
                      Agentic Mode (Tool-Use)
                    </label>
                    <input type="checkbox" className="toggle-checkbox" checked={agentic} onChange={(e) => setAgentic(e.target.checked)} />
                  </div>
                  <AnimatePresence>
                    {agentic && (
                      <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden mt-3">
                        <textarea 
                          rows={3}
                          className="w-full bg-[#0f1115] border border-purple-900/50 rounded-lg p-3 text-sm focus:ring-2 focus:ring-purple-500 outline-none"
                          value={tools}
                          onChange={(e) => setTools(e.target.value)}
                          placeholder="List tools available to the agent..."
                        />
                      </motion.div>
                    )}
                  </AnimatePresence>
                </div>

                <div className="pt-4 border-t border-gray-800 space-y-3">
                  <div className="flex items-center justify-between">
                    <label className="text-sm font-medium text-gray-400">Multi-Stage (Critique/Refine)</label>
                    <input type="checkbox" checked={multiStage} onChange={(e) => setMultiStage(e.target.checked)} />
                  </div>
                  <div className="flex items-center justify-between">
                    <label className="text-sm font-medium text-gray-400">RAG (Golden Examples)</label>
                    <input type="checkbox" checked={useRag} onChange={(e) => setUseRag(e.target.checked)} />
                  </div>
                </div>

                <button 
                  onClick={handleGenerate}
                  disabled={loading}
                  className={`w-full py-4 mt-4 rounded-xl font-bold flex items-center justify-center transition-all ${loading ? 'bg-indigo-600/50 cursor-not-allowed' : 'bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 shadow-lg hover:shadow-indigo-500/25'}`}
                >
                  {loading ? (
                    <><RefreshCw className="w-5 h-5 mr-3 animate-spin" /> Compiling Prompt...</>
                  ) : (
                    <>Run DSPy Optimizer</>
                  )}
                </button>
              </div>
            </div>
          </div>

          {/* Right Column: Results */}
          <div className="lg:col-span-8 flex flex-col space-y-6">
            
            {/* 1. Metric Score & Reasoning Panel */}
            <AnimatePresence mode="wait">
              {result && (
                <motion.div 
                  initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}
                  className="bg-[#161922] border border-gray-800 rounded-2xl p-6 shadow-2xl flex items-center space-x-6 gap-4"
                >
                  <div className="flex flex-col items-center justify-center min-w-[120px] p-4 bg-[#0f1115] rounded-xl border border-gray-800">
                    <Activity className={`w-8 h-8 ${result.score > 0.7 ? 'text-green-400' : 'text-orange-400'} mb-2`} />
                    <span className="text-sm text-gray-400 font-medium">Metric Score</span>
                    <span className={`text-2xl font-bold ${result.score > 0.7 ? 'text-green-400' : 'text-orange-400'}`}>
                      {(result.score * 100).toFixed(1)}%
                    </span>
                  </div>
                  <div className="flex-1">
                    <h3 className="text-sm font-semibold text-gray-400 mb-2 uppercase tracking-wide">Judge Reasoning</h3>
                    <p className="text-sm text-gray-300 leading-relaxed italic bg-[#0f1115] p-4 rounded-xl border border-gray-800">
                      "{result.reasoning}"
                    </p>
                  </div>
                </motion.div>
              )}
            </AnimatePresence>

            {/* 2. System Prompt Visualizer */}
            <div className="flex-1 bg-[#161922] border border-gray-800 rounded-2xl shadow-2xl flex flex-col overflow-hidden relative min-h-[400px]">
              <div className="flex items-center justify-between p-4 border-b border-gray-800 bg-[#1a1e28]">
                <h2 className="text-sm font-semibold flex items-center text-gray-300">
                  <FileJson className="w-4 h-4 mr-2 text-indigo-400" />
                  Optimized System Prompt {loading && <span className="ml-3 px-2 py-0.5 rounded text-xs bg-indigo-500/20 text-indigo-300 animate-pulse">Running DSPy Telemetry...</span>}
                </h2>
                {result && (
                  <button onClick={copyToClipboard} className="text-gray-400 hover:text-white transition-colors flex items-center text-sm">
                    {copied ? <CheckCircle2 className="w-4 h-4 mr-1 text-green-400" /> : <Copy className="w-4 h-4 mr-1" />}
                    {copied ? 'Copied!' : 'Copy'}
                  </button>
                )}
              </div>
              <div className="p-4 flex-1 overflow-auto bg-[#0a0c10] font-mono text-sm">
                {result ? (
                  <pre className="text-gray-300 whitespace-pre-wrap leading-relaxed">{result.prompt}</pre>
                ) : (
                  <div className="h-full flex items-center justify-center flex-col text-gray-600">
                    <Wand2 className="w-12 h-12 mb-4 opacity-20" />
                    <p>Waiting for generation...</p>
                  </div>
                )}
              </div>
            </div>

            {/* 3. Evolution Trace Viewer */}
            <AnimatePresence>
              {result && result.trace && result.trace.length > 0 && (
                <motion.div 
                  initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }}
                  className="bg-[#161922] border border-gray-800 rounded-2xl shadow-2xl overflow-hidden"
                >
                  <div className="p-4 border-b border-gray-800 bg-[#1a1e28] flex items-center">
                    <h2 className="text-sm font-semibold flex items-center text-gray-300">
                      <RefreshCw className="w-4 h-4 mr-2 text-green-400" />
                      DSPy Evolution Trace ({result.trace.length} Steps)
                    </h2>
                  </div>
                  <div className="p-4 bg-[url('https://www.transparenttextures.com/patterns/cubes.png')] bg-opacity-20">
                    <div className="space-y-4">
                      {result.trace.map((tr: any, idx: number) => (
                        <div key={idx} className="bg-[#0f1115] border border-gray-800 rounded-lg p-4">
                          <div className="flex items-center justify-between mb-2">
                            <span className="text-xs font-bold px-2 py-1 rounded bg-gray-800 text-gray-300 uppercase">
                              Step {idx + 1} / {result.trace.length}
                            </span>
                          </div>
                          <div className="text-xs text-gray-500 truncate mb-1">Response:</div>
                          <pre className="text-xs text-green-400/80 font-mono bg-black/50 p-3 rounded-md overflow-hidden">{JSON.stringify(tr.response, null, 2)}</pre>
                        </div>
                      ))}
                    </div>
                  </div>
                </motion.div>
              )}
            </AnimatePresence>

          </div>
        </div>
      </div>
    </div>
  );
}
