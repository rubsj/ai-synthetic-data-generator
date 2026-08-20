Day1 
phase 1 - before this phase completed forensic diagnostic to confirm the error is at the correction step and not at the re-judge stage. The error is at correction stage because I have catchall scenario and after error is caught the input is being returned as is and so there is no way of knowing which ones are returned as is because it worked and which returned because it errored. 
In this phase I have written four tests to prove current error scenarios these tests are 
- test_current_catchall_reproduces_no_op : this test currently passes and proves catchall is just spitting the input as output causing silent error consumption
- test_raises_when_no_record_changed : this test fails , This test asserts that calling correct_batch() will raise the CorrectionNoOpError
- test_reports_per_record_outcomes : this fails currently because the current function does not return the count of corrected or failed records and test does expect it
- test_evaluate_batch_accounts_for_failures : this test also fails as the failed record is not getting counted in total records leading to under statement of error count ratio
I have written these tests one passing and rest three failing to reproduce the error in tests so that when the code is actually fixed the tests will pass and prove the fix actually fixes what it claims to have fixed. Basically by writing failing tests its proving that the error scenario can be reproduced and has been reproduced and once fix is done the test will prove that the fix will actually fix the issue.

One important thing that I had to do to write this test is to import `CorrectionNoOpError` at the test level import and not at global test file level import because this error does not currently exists, if its imported at global level Python will try to resolve this import the moment the file is encounted and hence will cause failure to all the tests in this file which I don't want. I need one test to pass and to make that happen I had to import it directly in the test which will fail currently anyway.

In this phase 1 also made one docstring fix . `evaluator.py:113-114` claimed the cache key combines the judge prompt *and* the record `trace_id`. this is incorrect trace_id is not considered when caching , the cache only considers content which is driven by system prompt and user prompt only. 
The cache is meant to prevent fresh API call when same content is being asked for and hence I need content key (system prompt plus the user prompt, and the user prompt embeds category, difficulty, and the full record JSON ) which is what the code actually has

The old docstring incorrectly added trace_id as the key condition which would have meant even if the content is changed for the same trace id cache will always be hit and that would have made the whole cache logic incorrect.
the actual code has the right caching logic identical text leads to identical key which leads to cache hit; any change to the text content will lead to different key which will force cache miss that will lead to fresh judge call.

currently in test code setting use_cache=False only skips reading cache files however the code `_save_correction_cache()` runs unconditionally everytime there is any correction and this causes cache write to happen even when there is no change in the cache file. I need the cache write code also to write cache conditionally so that when we say cache is hit its truly hit for read and write both


The catch-all bug and cache-write bug are actually same shape of mistake - an API whose name suggests it does more than it really does. The catch all was swallowing the exception and returning a default  which was same as input string, and hence causing the exception to really be swallowed similarly `use_cache=False` led us to believe that there is no cache interaction but in reality it turned out to be no read cache only since we can clearly see it was doing cache write. Both the isssues were found by doing debugging and could not be found by doing code review only.

## Phase 2
In this phase we built RunContext. RunContext maintains run identity of the pipeline. In this phase RunContext is only created , its not yet threaded through the pipeline.
We created `run_context.py` file. 
In V1 we had catchall pass through approach of handling error where swallowed error meant , there was no way to determine if the record failed or did it report sucess with failed data. In this phase we have now created `CorrectionStageResult` and `EvaluationStageResult`.
CorrectionStageResult maintains accounting for each record for correct_batch() run. In this class the `records` field holds all the records i.e.  corrected, clean, failed, and skipped all get appended to this records properties and hence the total is calculated by calling len(self.records)
EvaluationStageResult maintains accounting for each record for evaluate_batch() run. In case of evaluation `records` holds only the judged results because a judgeRecord is produced only by a successful judge call. for failed judge call there is nothing to append to records and the  evaluate_batch() only increments the failed and hence to calculate total records this formula is used `len(self.records) + self.failed`

change count is kept as computed property so that there is never any opportunity for any code to record the number which does not match the computed property value. Same fact stored as two different variables lead to the problems in R1.
EvaluationStageResult does not have clean/skipped fields because in evaluation phase only judging is done and no correction is done. Since clean/skipped is appropriate state when any correction is done hence its not applicable for evaluation stage result. This is also partly the reason why the planned `RecordOutcome` was not needed. The Record outcome was created as planned but was not used and hence removed . It was  not needed because EvaluationStageResult does not have clean/skipped fields and CorrectionStageResult counts are plain ints and not typed against this planned object

RecordOutcome being a deadcode introduced in this phase was caught only because , I questioned its usage. In real projects as well team creates code which is meant to do something and looks like doing something but in reality is dead code and adding to tech debt. Dead code leads to bugs by virtue of the fact that no one realizes its not needed and we keep maintaining it


