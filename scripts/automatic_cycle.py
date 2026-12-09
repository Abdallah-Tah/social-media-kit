"""Deterministic scheduled entry point for the owner-scoped daily release."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent.config import ROOT, load_env
from agent.editorial.automatic import automatic_release, preflight, state_root
from agent.editorial.delivery import locked

DRAFT_INSTRUCTIONS = (
    'Prepare exactly one verified Build With Abdallah draft. This worker is DRAFT ONLY.\n'
    'Never publish, distribute, request Telegram approval, change policy or call any\n'
    'release command. The deterministic cycle alone owns publication and owner receipts.\n'
    '\n'
    'Work only in /home/abdaltm86/social-media-kit. '
)

NEWS_INSTRUCTIONS = (
    "Use today's newest content/feed/YYYY-MM-DD.json as leads, but never treat Hacker News, Reddit, an aggregator, or a model statement as evidence. Prefer important, current AI/agent-AI research (including credible Chinese and other international research), developer frameworks, language/runtime releases, and practical developer tooling. Reject politics, general-interest stories, trading, cryptocurrency, and unrelated material.\n"
    '\n'
    'Research the best eligible lead using current web access. Verify the actual event date and every material factual claim against primary sources; add an independent source when available. Keep event_at, source_published_at, collected_at, and article_published_at distinct. Do not describe an old event as new. Do not invent dates, versions, quotes, measurements, URLs, repositories, or execution results.\n'
    '\n'
    'Write one concise professional English brief within the editorial word limits (news <=400 prose words; analysis <=600; tutorial <=800). Use a clear title, short Summary, What changed, Why it matters, What to do, and Sources. Avoid duplicated headings, hype, filler, fake recency, unsupported superlatives, and generic source labels. Every source must be a real direct URL. News analysis needs no code and must record NOT_APPLICABLE with a clear code decision. If you choose a tutorial instead, all code must be runnable and pass the trusted execution gate.\n'
    '\n'
    'READER-VALUE REQUIREMENT: Answer "What can the reader understand, decide, or do here that the original announcement did not help them do?" A rewritten announcement plus generic advice is not enough. Add a specific usable artifact: a worked example, architecture-specific decision checklist, evidence-backed comparison, or tested implementation. Use at least two concrete checklist/decision steps or runnable code in a clearly headed section with at least 40 words. Label illustrative examples as illustrative, not tested. Do not fabricate expertise, benchmarks, or personal experience. '
)

VERIFICATION_INSTRUCTIONS = (
    'The evidence record must include reader_value with gain_type (understand|decide|do|save_time), takeaway (specific >=12 words), beyond_announcement (specific >=12 words explaining added value), section_heading (exact H2 text of the usable artifact), and revision_hash equal to content_hash(title, body). If there is no genuine added value, HOLD the draft rather than filling the schedule. The automated gate checks structure; you must critically review usefulness as well.\n'
    '\n'
    'Create a revision-bound evidence record and run agent.editorial.draft_pipeline.run. Evidence excerpts must directly support their mapped claims. Continue only when the result is READY_FOR_EDITORIAL_REVIEW, claim_review is CLAIM_REVIEW_PASSED, editorial_status is EDITORIAL_CHECKS_PASSED, code_status is CODE_VERIFIED or NOT_APPLICABLE with a decision, and reason_codes is empty.\n'
    '\n'
    'Save draft.json, evidence.json and result.json together in a unique directory\n'
    'below the workspace state directory, using agent.editorial.draft_pipeline.run.\n'
    'Read the actual pipeline schema first. Do not fabricate claim review, evidence,\n'
    'code results or gate status. If every gate passes, output exactly one final JSON\n'
    'object with candidate_directory containing the absolute result directory path.\n'
    'Otherwise return a JSON object with status HELD and the actual reason. Do not\n'
    'emit Markdown fences around the JSON. Do not weaken or retry around held gates.\n'
)

DRAFT_PROMPT = DRAFT_INSTRUCTIONS + NEWS_INSTRUCTIONS + VERIFICATION_INSTRUCTIONS


def draft_prompt(lesson=None):
    if lesson is None:
        return DRAFT_PROMPT
    number, title, exercise = lesson
    authored_copy = ''
    if number == 1:
        authored_copy = (
            'Read content/series/part-01.md and use that authored copy for this chapter. '
            'Use the first H1 as the title and use the rest of the Markdown as the body. '
            'Preserve the example, exercise, and source links. Verify the material claims '
            'and evidence with the same pipeline as every other draft. The two cited sources '
            'are Martin Fowler’s article dated 21 August 2013 and Dan Koe’s newsletter edition '
            'dated 23 December 2025. Confirm those dates and use exact supporting excerpts. '
            'Hold the draft if the authored copy fails a gate.\n\n'
        )
    return (
        DRAFT_INSTRUCTIONS
        + f'Write chapter {number} of the beginner series using this exact title: {title}\n'
        + f'The exercise for this chapter: {exercise}.\n\n'
        + authored_copy
        + 'Write a professional, plain-English tutorial for someone shipping a first app with a '
          'coding agent. Use the fictional media lab’s equipment checkout app with sample data '
          'as the worked example. Explain unfamiliar terms at first use. Open with a specific mistake a '
          'beginner might make and its visible consequence. In ## Summary, state exactly what '
          'the reader will finish. Show the filled-in example so the reader can compare their work '
          'against it. Keep the example narrow enough to complete in one sitting.\n\n'
          'In ## Try it, give at least three explicit steps and enough detail for the reader to '
          'complete the exercise independently. Have them identify a recurring mistake, decide '
          'what they want to see instead, take one small action, and check an observable result. '
          'Include what to change if the check fails. The reader makes the decisions and can use '
          'AI to help execute them. Close with one practical question that guides the next action. '
          'Use Dan Koe’s essay as inspiration for moving from reflection to action. Keep the '
          'language, structure, and worked example original. In chapter 1 acknowledge the '
          'inspiration with a descriptive link to the author’s essay, '
          'https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1. '
          'Use technical documentation or other primary sources to support technical claims.\n\n'
          'Record a prose-only exercise as content_type analysis and a chapter with runnable '
          'Python as tutorial. Aim for 400–600 prose words for analysis and at most 800 for a '
          'tutorial. Keep educational examples focused on the chapter’s one task. '
          'Choose durable, dated primary sources. Cite real direct URLs with descriptive labels '
          'in ## Sources and record their verified publication dates. Keep the evidence '
          'collection timestamp current, leave event_at unset for an evergreen lesson, and avoid '
          'recency language. Never invent source dates, quotes, experience, measurements, URLs, '
          'or test results. Label fictional inputs and illustrative outputs. If the lesson '
          'contains runnable Python, verify it via the trusted execution gate. Otherwise record '
          'NOT_APPLICABLE with the reason. Use Try it for reader_value.section_heading and explain '
          'in beyond_announcement what the exercise lets the reader do beyond reading the source '
          'documentation. Hold the draft if a beginner cannot complete and verify the exercise.\n\n'
        + VERIFICATION_INSTRUCTIONS
    )


def candidate_from_output(raw):
    envelope=json.loads(raw)
    # OpenClaw --json envelopes contain text payloads, not executable commands.
    payloads=envelope.get('result',{}).get('payloads',envelope.get('payloads',[]))
    texts=[p.get('text','') for p in payloads if isinstance(p,dict)]
    if not texts and 'candidate_directory' in envelope: texts=[raw]
    for text in reversed(texts):
        try: value=json.loads(text.strip())
        except (ValueError,TypeError): continue
        if isinstance(value,dict) and isinstance(value.get('candidate_directory'),str):
            return Path(value['candidate_directory'])
    raise ValueError('AUTOMATIC_DRAFT_HELD_OR_RESULT_MISSING')


def cycle():
    with locked(state_root()/'cycle.lock'):
        status=preflight()
        if status['status']=='RECOVERY_REQUIRED':
            record=json.loads((state_root()/(status['revision_hash']+'.json')).read_text())
            return automatic_release(Path(ROOT)/record['result_directory'])
        if status['status']!='READY': return status
        output=subprocess.run(['openclaw','agent','--agent','smkit-review',
            '--session-key','agent:smkit-review:automatic:'+status['editorial_day'],
            '--message',draft_prompt(status.get('series_lesson')),'--json','--timeout','1200'],
            cwd=ROOT,capture_output=True,text=True,timeout=1260,check=False)
        if output.returncode: raise ValueError('AUTOMATIC_DRAFT_WORKER_FAILED')
        return automatic_release(candidate_from_output(output.stdout))


def main():
    load_env()
    try:
        print(json.dumps(cycle()));return 0
    except (ValueError,RuntimeError,subprocess.SubprocessError):
        # Never emit worker output, credentials or remote response bodies.
        print(json.dumps({'status':'HELD','reason':'AUTOMATIC_CYCLE_REQUIRES_REVIEW'}));return 2


if __name__=='__main__': raise SystemExit(main())
