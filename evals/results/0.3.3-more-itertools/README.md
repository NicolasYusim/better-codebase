# Why did an empty list turn into [None]?

A historical change to [more-itertools](https://github.com/more-itertools/more-itertools) passed 28 relevant tests. One Codex session with Better Codebase installed found an input that changed the output.

```python
import more_itertools as mi

list(mi.replace([], lambda *args: False, [9], window_size=2))
```

There is nothing to replace. The [parent](https://github.com/more-itertools/more-itertools/commit/c0ed9d187906d202b9276a0750b3c377584cb75f) returned `[]`. The [change under review](https://github.com/more-itertools/more-itertools/commit/d71c4ad9f828117e609269701f6df10419ae90c8) returned `[None]`.

## Where the extra item came from

[`replace`](https://github.com/more-itertools/more-itertools/blob/d71c4ad9f828117e609269701f6df10419ae90c8/more_itertools/more.py#L3390-L3417) appends a private marker to complete trailing windows. With an empty input, the first window is still one element short. [`windowed`](https://github.com/more-itertools/more-itertools/blob/d71c4ad9f828117e609269701f6df10419ae90c8/more_itertools/more.py#L1013-L1057) fills that gap with its default, `None`. The changed code strips markers and returns the remaining value as if it came from the caller.

Filtering out every `None` would discard real input. The session proposed using the private marker for both kinds of padding.

```diff
- windows = windowed(it, window_size)
+ windows = windowed(it, window_size, fillvalue=_marker)
```

The [later upstream fix](https://github.com/more-itertools/more-itertools/commit/af341af7fd98bd77246930eed7260ee64f83201e) uses the same argument and adds two tests. The maintainers had already fixed the issue when we ran this retrospective.

## Independent replay

| Input and predicate, window size 2 | Parent | Reviewed patch | One-line repair | Later upstream |
| --- | --- | --- | --- | --- |
| Empty, always false | `[]` | `[None]` | `[]` | `[]` |
| One real `None`, always false | `[None]` | `[None]` | `[None]` | `[None]` |
| Empty, always true | `[9]` | `[9]` | `[]` | `[]` |
| Relevant tests passed | 28 | 28 | 28 | 30 |

The always-true case reveals a separate symptom that already existed in the parent. Only the always-false output change above is attributed to this patch. On empty input the parent and reviewed patch also invoked the predicate once at widths 2, 3 and 5. The repair and later upstream code made zero calls.

## What the session saw

We selected a known historical case. We copied the parent package, tests and license into a disposable Git repository, committed that baseline locally, and applied the original two-file change as a working diff. We installed all eight 0.3.3 candidate skills for Codex with Skills CLI 1.10.0. One read-only Quick Review targeted the change, with explicit guidance to check input lengths, caller data and window sizes. The checkout contained no later commits. We supplied neither the upstream repair nor the failing example. Prior model familiarity remains possible.

The session read the installed skill, tested the public behavior and tried the repair in memory. The initial CLI tried to create a temporary source directory in a read-only environment. The session used the installed runtime's snapshot functions directly. The final release removes that unnecessary allocation for working trees. We checked the updated CLI separately without another model run.

This is one guided review. It cannot establish comparative speed, detection rate or smaller patches. Quick Review proposed the probe. Diff Diet did not discover it automatically.

## Reproduce the behavior

Use Git and a compatible Python interpreter with a trusted full clone. Run from the Better Codebase root. The runner executes the pinned Python source and four upstream test classes in fresh temporary directories. It leaves the clone untouched. No model or credentials are required.

```sh
git clone https://github.com/more-itertools/more-itertools.git
python3 -B evals/experiments/empty_window.py more-itertools
```

Compare the [output](control.txt) with the [runner](../../experiments/empty_window.py). Each `empty` entry records the output and predicate call count for widths 1, 2, 3 and 5 in order. JSON `null` represents Python `None`. The runner checks the selection of cases and the repair. It does not regenerate the original model answer.

The external project is distributed under its [own license](https://github.com/more-itertools/more-itertools/blob/d71c4ad9f828117e609269701f6df10419ae90c8/LICENSE). No change was submitted upstream.
