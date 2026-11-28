"""Terminus-2 with a per-trial provider-reported completion-token ceiling.

The ceiling includes reasoning when the provider counts it in completion usage.
Prompt usage is logged separately. Requests with ambiguous usage invalidate the
trial rather than allowing a retry to spend unaccounted tokens.
"""
import asyncio
from contextvars import ContextVar
import json
from pathlib import Path

import litellm
from harbor.agents.terminus_2.terminus_2 import Terminus2


class TokenLimitReached(Exception):
    pass


class BudgetUsageError(Exception):
    pass


class CompletionBudget:
    def __init__(self, limit, parameter, logfile):
        if not isinstance(limit, int) or limit <= 0:
            raise ValueError("Expected a positive token ceiling")
        if parameter not in {"max_tokens", "max_completion_tokens"}:
            raise ValueError("Unsupported completion-token parameter")
        self.limit = limit
        self.parameter = parameter
        self.logfile = logfile
        self.completion_tokens = 0
        self.prompt_tokens = 0
        self.invalid = False
        self.lock = asyncio.Lock()

    def write(self, event, **data):
        with self.logfile.open("a", encoding="utf-8") as out:
            out.write(json.dumps({"event": event, "limit": self.limit, **data}) + "\n")

    async def call(self, completion, args, kwargs):
        async with self.lock:
            if self.invalid:
                raise BudgetUsageError("Usage accounting is invalid")
            remaining = self.limit - self.completion_tokens
            if remaining <= 0:
                raise TokenLimitReached("Completion-token ceiling reached")
            allowed = set(kwargs.get("allowed_openai_params") or ())
            allowed.add(self.parameter)
            kwargs.update({self.parameter: remaining, "allowed_openai_params": sorted(allowed), "num_retries": 0})
            self.write("request", requested=remaining, parameter=self.parameter)
            try:
                response = await completion(*args, **kwargs)
                usage = response.usage
                generated, prompt = usage.completion_tokens, usage.prompt_tokens
                if not (isinstance(generated, int) and 0 <= generated <= remaining
                        and isinstance(prompt, int) and prompt >= 0):
                    raise BudgetUsageError("Missing or out-of-budget provider usage")
            except BaseException as error:
                self.invalid = True
                self.write("invalid", error=type(error).__name__)
                raise
            self.completion_tokens += generated
            self.prompt_tokens += prompt
            details = getattr(usage, "completion_tokens_details", None)
            self.write("response", prompt_tokens=prompt, completion_tokens=generated,
                       reasoning_tokens=getattr(details, "reasoning_tokens", None),
                       total_completion_tokens=self.completion_tokens)
            return response


_budget = ContextVar("x4_budget", default=None)
_acompletion = litellm.acompletion


async def _budgeted_completion(*args, **kwargs):
    budget = _budget.get()
    if budget is None:
        return await _acompletion(*args, **kwargs)
    return await budget.call(_acompletion, args, kwargs)


litellm.acompletion = _budgeted_completion


class BudgetedTerminus2(Terminus2):
    def __init__(self, logs_dir, x4_completion_budget, x4_budget_parameter, **kwargs):
        super().__init__(logs_dir=logs_dir, **kwargs)
        if kwargs.get("use_responses_api"):
            raise ValueError("X4 budget requires the chat-completions API")
        self.x4_budget = CompletionBudget(x4_completion_budget, x4_budget_parameter,
                                          Path(logs_dir) / "x4-budget.jsonl")

    async def run(self, instruction, environment, context):
        budget = self.x4_budget
        marker = _budget.set(budget)
        status = "finished"
        try:
            await super().run(instruction, environment, context)
        except TokenLimitReached:
            status = "ceiling_reached"
        except BaseException:
            status = "invalid_usage" if budget.invalid else "interrupted"
            raise
        finally:
            budget.write("end", status=status, valid=not budget.invalid,
                         total_completion_tokens=budget.completion_tokens,
                         total_prompt_tokens=budget.prompt_tokens)
            _budget.reset(marker)
