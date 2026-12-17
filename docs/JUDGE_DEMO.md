# Showing the Andaaz Engine in 90 seconds

Open `http://localhost:3000/recipes/gajar-ka-halwa/understood`. This is the hand-written sample and is labelled as demo data; say so. If AWS is set up, use a recipe made from a real video instead and everything below is live output.

## The script

**1. The problem (15 s).** Point at column 1.

> "Dadi says *thoda sa ghee daal do*. Add a little ghee. Every family recipe is full of this. How much is a little?"

**2. What any transcription app gives you (20 s).** Click **Words only**.

> "Here's what you get if you transcribe the video and give it to an LLM. It knows ghee goes in. It has no idea how much, and no way to find out. An ordinary app either stops here or makes up '2 tablespoons'."

**3. What we do (25 s).** Click **Words + video**.

> "We have the exact second she said it, so we go back to that second in the video and take three frames: before, as she says it, after. Same model, same words, plus those frames. Now the answer is: one heaped scoop, from that small steel spoon."

Scroll to **The evidence** and press play, or click the three frames.

**4. The part we're proud of (15 s).** Point at the shield note, then select **Milk**.

> "It still doesn't say teaspoons, because nobody measured teaspoons. And for the milk, the pot's level is never visible, so it says no estimate. Any amount the model invents is removed in code before it's saved."

**5. Close the loop (15 s).** Select **Ghee**, click **Enter the measurement**, type `2`, save.

> "What the AI can't know, the family does. They answer once, and it's part of the recipe for the next generation."

If there is time, **Carrot colour** is a good second example: "*jab aisa ho jaye*, when it becomes like this. Like what? Only the video knows."

## Questions judges tend to ask

**How do you find the moments?** A phrase list in Hindi and Hinglish, matched against Amazon Transcribe's word-level output. No model involved, so the timestamps are exact and it costs nothing.

**How do we know the video is doing the work?** Both readings get byte-for-byte the same text. The second call adds three images per moment and nothing else. There is a test that asserts this.

**How do you stop hallucinated measurements?** Three layers. The words-only output schema has no quantity field. The prompts forbid units. And a deterministic check removes any number-plus-unit that isn't in what the cook said, in either script, before the recipe is saved. It checks that the amount was said; it doesn't prove the model attached it to the right ingredient, which is one reason a family member confirms.

**What runs on AWS?** Amazon Transcribe for speech, Amazon Bedrock through AWS Strands Agents for the frames, the recipe and both readings, S3 for staging audio. FFmpeg, OpenCV and PySceneDetect run locally.
