import { describe, expect, it } from 'vitest';

import { createSseParser, type NotesStreamEvent } from './chatClient';

describe('createSseParser', () => {
    it('preserves events split across arbitrary chunks and CRLF delimiters', () => {
        const received: NotesStreamEvent[] = [];
        const parser = createSseParser((event) => received.push(event));
        const wire = [
            'data: {"type":"status","text":"Anchoring"}\r\n\r\n',
            'data: {"type":"transcript","markdown":"# Transcript\\nمتن"}\r\n\r\n',
            'data: {"type":"notes","markdown":"# Notes"}\r\n\r\n',
        ].join('');

        for (let index = 0; index < wire.length; index += 3) {
            parser.push(wire.slice(index, index + 3));
        }
        parser.finish();

        expect(received).toEqual([
            { type: 'status', text: 'Anchoring' },
            { type: 'transcript', markdown: '# Transcript\nمتن' },
            { type: 'notes', markdown: '# Notes' },
        ]);
    });
});
