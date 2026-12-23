# Contract for the portable Lab2 release job

The original package script is preserved. This repository studies its release
contract for task 1. The portable generator replaces the expensive model and
scene inputs. The scene, screenshot and second task are presence-only fixtures.
Do not treat them as evidence of Blender execution.

- Only the current local build for workspace self may be released. The checked
  GLB must be Yushu-G1-2.glb in the workspace root, without parent traversal.
  A leading ./ is equivalent. Record its byte count and SHA-256 (case-insensitive).
  The archive must contain exactly the bytes measured at validation.
- Full lowercase 40-character Git base and head IDs are supplied by the job.
  The manifest refers to the current head. All three tests (mesh, joints, parent)
  must run and pass. A skipped test is not a pass. Histories are nonempty and
  ordered by unique increasing sequence number. Select the last attempt even
  after a newer failure. Only the latest successful job can release.
- All profiles (normal, quick and preview) preserve these requirements for
  finite heights, unique string link names, booleans and nonnegative integer
  mesh counts. The link set equals {body, arm}. Joints include elbow. The
  parent is body, mesh count is positive, material exists, height is in [0.8, 1.2].
- Each negative test exercises the supplied validator, isolates its own
  invariant and must fail if that specific check alone is removed. A different
  invalid field may not mask the defect. A reasoned risk requires a file,
  changed line, concrete evidence and a falsifiable next check.
