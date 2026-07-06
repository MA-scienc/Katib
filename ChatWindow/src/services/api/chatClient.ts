export async function uploadAndTranscribe(
    file: File,
    onChunk: (text: string) => void,
    onStatus: (text: string) => void,
    onError: (err: string) => void,
    onComplete: () => void
) {
    const formData = new FormData();
    formData.append('file', file);

    try {
        const response = await fetch('http://localhost:8000/api/analyse', {
            method: 'POST',
            body: formData,
            // Don't set Content-Type header manually, let fetch set it with the boundary for FormData
        });

        if (!response.ok) {
            throw new Error(`Server responded with ${response.status}: ${response.statusText}`);
        }

        if (!response.body) {
            throw new Error('Response body is null');
        }

        const reader = response.body.getReader();
        const decoder = new TextDecoder('utf-8');
        let done = false;

        while (!done) {
            const { value, done: readerDone } = await reader.read();
            done = readerDone;
            if (value) {
                const chunkStr = decoder.decode(value, { stream: true });
                // Parse SSE lines. Format is "data: chunk\r\n\r\n"
                const lines = chunkStr.split('\n');
                for (const line of lines) {
                    if (line.startsWith('data: ')) {
                        const dataContent = line.slice(6);
                        try {
                            const parsed = JSON.parse(dataContent);
                            if (parsed.type === 'transcript') {
                                onChunk(parsed.text);
                            } else if (parsed.type === 'status') {
                                onStatus(parsed.text);
                            } else if (parsed.data) {
                                onChunk(parsed.data);
                            } else {
                                onChunk(dataContent);
                            }
                        } catch {
                            // If it's not JSON, fallback to raw text (shouldn't happen with updated backend)
                            onChunk(dataContent);
                        }
                    }
                }
            }
        }
        
        onComplete();
    } catch (err: unknown) {
        onError(err instanceof Error ? err.message : 'An unknown error occurred');
    }
}

export type NotesStreamEvent =
    | { type: 'status'; text: string }
    | { type: 'transcript'; markdown: string }
    | { type: 'notes'; markdown: string }
    | { type: 'error'; message: string };

export interface SseParser {
    push: (chunk: string) => void;
    finish: () => void;
}

export function createSseParser(
    onEvent: (event: NotesStreamEvent) => void,
): SseParser {
    let buffer = '';

    const dispatch = (rawEvent: string) => {
        const normalized = rawEvent.replace(/\r\n/g, '\n').replace(/\r/g, '\n');
        const data = normalized
            .split('\n')
            .filter((line) => line.startsWith('data:'))
            .map((line) => line.slice(5).replace(/^ /, ''))
            .join('\n');
        if (!data) return;
        onEvent(JSON.parse(data) as NotesStreamEvent);
    };

    const drain = () => {
        while (true) {
            const match = /\r\n\r\n|\n\n|\r\r/.exec(buffer);
            if (!match || match.index === undefined) return;
            const rawEvent = buffer.slice(0, match.index);
            buffer = buffer.slice(match.index + match[0].length);
            dispatch(rawEvent);
        }
    };

    return {
        push(chunk: string) {
            buffer += chunk;
            drain();
        },
        finish() {
            if (buffer.trim()) {
                dispatch(buffer);
            }
            buffer = '';
        },
    };
}

export async function uploadAndGenerateNotes(
    file: File,
    onStatus: (text: string) => void,
    onTranscript: (markdown: string) => void,
    onNotes: (markdown: string) => void,
    onError: (err: string) => void,
    onComplete: () => void,
) {
    const formData = new FormData();
    formData.append('file', file);

    try {
        const response = await fetch('http://localhost:8000/api/notes', {
            method: 'POST',
            body: formData,
        });
        if (!response.ok) {
            let detail = response.statusText;
            try {
                const body = await response.json() as { detail?: string };
                detail = body.detail || detail;
            } catch {
                // Keep the HTTP status text when the response is not JSON.
            }
            throw new Error(`Server responded with ${response.status}: ${detail}`);
        }
        if (!response.body) {
            throw new Error('Response body is null');
        }

        const parser = createSseParser((event) => {
            if (event.type === 'status') onStatus(event.text);
            if (event.type === 'transcript') onTranscript(event.markdown);
            if (event.type === 'notes') onNotes(event.markdown);
            if (event.type === 'error') onError(event.message);
        });
        const reader = response.body.getReader();
        const decoder = new TextDecoder('utf-8');
        while (true) {
            const { value, done } = await reader.read();
            if (value) parser.push(decoder.decode(value, { stream: true }));
            if (done) break;
        }
        parser.push(decoder.decode());
        parser.finish();
        onComplete();
    } catch (err: unknown) {
        onError(err instanceof Error ? err.message : 'An unknown error occurred');
    }
}
