# Kick-off call: recording transcript

*Recorded Wednesday 25 November 2026. The working part of a longer call (introductions and scheduling cut).
Automatic transcript, lightly cleaned up; some crosstalk removed.*

**On the call**

- **Renata Vale**, VP Customer Experience (sponsor)
- **Marcus Lindqvist**, Director of Terminal Operations
- **Priya Raman**, Customer Service Team Lead
- **Joel Ferris**, IT Manager (owns the TMS)
- **FDE**, forward deployed engineer

---

**[00:00] Renata:** Thanks everyone. So, as I said in the email, we want to get into AI. The obvious place is
tracking. Customers ask where their freight is all day long, it's half our calls, and a bot could answer
that at three in the morning.

**[00:21] FDE:** Before we talk about the bot, can I ask what happens today when a customer calls with that
question?

**[00:28] Priya:** They get one of my agents, eventually. The agent puts the PRO into the TMS and reads out
the last scan. If it's simple, it's a two-minute call.

**[00:40] FDE:** And when it isn't simple?

**[00:43] Priya:** Then the agent calls the terminal. And waits. And the terminal says "oh yeah, that one
got refused yesterday, we sent an email". So the agent apologises and the customer is cross because nobody
told them.

**[00:58] Renata:** Which is why we need something faster than a person.

**[01:03] FDE:** Where does that email go, the one the terminal sent?

**[01:07] Marcus:** exceptions@. Every terminal sends their exceptions there. Drivers forward stuff, the
cartage partners send stuff, sometimes the customers write in directly. Denise reads it.

**[01:18] FDE:** One person?

**[01:20] Marcus:** One dispatcher, between everything else she does. She types each one into the TMS so it
shows up as an exception. Then customer service is supposed to see it and call the shipper.

**[01:31] FDE:** How long does that take, from the email arriving to it being in the TMS?

**[01:35] Marcus:** Depends on the day. A couple of hours. Longer on a Friday.

**[01:39] Priya:** It's longer than that. I put it in my November report. We checked fifty. The median was
over nine hours.

**[01:46] Marcus:** Fifty is not a lot.

**[01:48] Priya:** It's fifty more than anyone else checked.

**[01:52] Renata:** Okay, okay. This is exactly my point though. People are the bottleneck. If the AI can
read the TMS and talk to the customer, we take the people out of it.

**[02:03] FDE:** If the exception isn't in the TMS yet, what would the bot say?

**[02:07] Priya:** "In transit". Which is what my agents say too, until they call the terminal.

**[02:12] Renata:** Well, then the bot needs to be connected to the emails as well.

**[02:15] FDE:** Let's come back to that, I think it's important. Priya, of the "where is my freight" calls,
how many are that case, where something already went wrong?

**[02:22] Priya:** In our sample, about six in ten. The rest are people checking on freight that's fine, and
a few where the TMS just says the wrong thing.

**[02:31] FDE:** The wrong thing how?

**[02:33] Priya:** Like it says in transit and the customer says "it's sitting in my warehouse, I signed for
it on Tuesday". It's not many. But it's embarrassing.

**[02:42] Joel:** That's the terminals scanning late.

**[02:44] Marcus:** It's not the terminals. The scans are right.

**[02:46] Joel:** Some of them come in the nightly batch from Dallas and Indianapolis, the older handhelds.
They get to us a day or two later. The TMS handles it.

**[02:54] FDE:** I'll look at that. Joel, can you tell me about the API?

**[02:58] Joel:** Sure. It's REST, version 1, you've got a key. You put it in an `X-Api-Key` header. Shipments,
events per shipment, the exception codes, and you can post an exception. Pages are numbered, up to a hundred
per page. Sixty requests a minute per key, and if you go over you get a 429 with a `Retry-After` like
everybody does.

**[03:17] FDE:** Anyone else using it today?

**[03:19] Joel:** Renata's dashboard, the one the intern built in the summer. He said he could only ever get
two hundred shipments out of it, but I looked at it and I think his loop was wrong. We've got four hundred
or so live in the system at any time.

**[03:31] FDE:** Noted. And the post: if I send the same exception twice?

**[03:35] Joel:** Send an `Idempotency-Key`. We dedupe on the key.

**[03:38] FDE:** On the key only, or the key and what's in the request?

**[03:41] Joel:** The key. That's what it's for, isn't it?

**[03:44] FDE:** I'll check how it behaves. Where do the scans come from?

**[03:47] Joel:** EDI feed from the terminal handhelds. It sometimes sends the same scan twice when the
connection drops. Never bothered to clean it up, it's harmless, the status is the same.

**[03:58] Marcus:** The Memphis ones look weird in the portal too. Memphis still has the old scanners.

**[04:02] FDE:** Weird how?

**[04:04] Marcus:** Hours off. A delivery at two in the afternoon shows as eight in the morning or something.
Everyone in Memphis knows to ignore it.

**[04:12] Joel:** Times in the API are UTC. It says so in the docs.

**[04:15] Marcus:** I'm just telling you what I see.

**[04:18] FDE:** That's useful, thank you. Let me ask about the emails themselves. Marcus, what's in a typical
exception email?

**[04:25] Marcus:** Short. "Refused, QF-whatever, need disposition." Drivers write like they text. Half of them
get the PRO wrong: they drop the QF, or type the letter O instead of zero. Sometimes two PROs in one email
when a whole trailer's stuck. Some of the Dallas customers write in Spanish.

**[04:42] FDE:** And what does Denise do with each one?

**[04:45] Marcus:** Finds the shipment. Picks the code. Types a note. If the binder says customer contact
yes, she flags it for customer service.

**[04:53] FDE:** The binder?

**[04:55] Marcus:** The exception code list. It's in what Renata sent you. It's a bit old, the dispatchers
know what to type in the TMS anyway.

**[05:02] Renata:** Can we get back to the assistant? I want to make sure we're building what the board
expects.

**[05:07] FDE:** Of course. What would make you say the pilot worked?

**[05:11] Renata:** Fewer calls. Happier customers. And honestly, something I can demo.

**[05:16] FDE:** Fewer calls of which kind?

**[05:18] Renata:** Where-is-my-freight calls.

**[05:20] Priya:** If customers heard from us first, half of those calls wouldn't happen. They don't call to
chat. They call because something's wrong and they found out from their own warehouse.

**[05:30] Renata:** Which the AI can fix by telling them straight away. The moment an exception comes in,
the customer gets a message. No waiting for Denise.

**[05:38] Marcus:** No. Absolutely not.

**[05:40] Renata:** Marcus.

**[05:41] Marcus:** Nothing goes to a customer without a dispatcher looking at it. Half the weather delays
clear up in an hour. If a robot tells a customer their freight is late and then it turns up on time, we look
like idiots. And damage, if anything says the word damage to a customer before claims has seen it, that's
a liability conversation. We never say who caused it.

**[05:59] Renata:** So we keep doing it slowly by hand forever?

**[06:02] Marcus:** I didn't say that. Make Denise faster. Don't replace her.

**[06:06] Priya:** And there's the guaranteed shipments.

**[06:08] FDE:** Tell me about those.

**[06:10] Priya:** If a guaranteed shipment is late for something that's our fault, the shipper gets the
whole linehaul charge back. Weather isn't our fault. A misroute is. So if something says "misrouted" when
it was weather, that's money. We paid out thirty-eight thousand in November.

**[06:24] Marcus:** And if the customer heard it from us first, they're a lot less angry about it.

**[06:28] Renata:** So we agree the customer should hear it first.

**[06:31] Marcus:** From us. Checked. Not from a bot that guessed.

**[06:34] FDE:** Let me play back what I'm hearing, and please correct me. The calls you want to remove are
mostly about exceptions that Quillfield already knew about but hadn't recorded or passed on. The delay is
the step between the email arriving and the exception being in the TMS with the customer told. Renata wants
that to be immediate; Marcus wants a dispatcher to check every exception before anything changes or goes
out, because of false alarms, claims and credits. Is that fair?

**[06:58] Renata:** That's fair. But I still want the assistant.

**[07:01] Marcus:** Fair.

**[07:02] Priya:** Fair. And whatever you build, it has to work at four on a Friday, not just in the demo.

**[07:07] FDE:** What would "fast enough" be?

**[07:09] Priya:** Same business day is what the service guide promises. Honestly, two hours would change
everything.

**[07:14] Marcus:** If Denise had the email, the shipment and the right code in front of her, ready to click,
she could do one in a minute.

**[07:20] Renata:** And who owns this, on our side?

**[07:22] Marcus:** Exceptions are mine. The terminals are mine.

**[07:24] Renata:** The customer messages are mine.

**[07:26] Joel:** And I'd like to know before anything writes into the TMS. We had an integration last year
that created eleven hundred duplicate exceptions in an afternoon.

**[07:33] FDE:** That's a good thing to know. One more: are there emails that should never get an action at
all?

**[07:38] Marcus:** Loads. Out-of-office replies, people asking for quotes, invoices, thank-you notes. And
the odd customer who thinks writing in capitals will get their freight there faster.

**[07:47] Priya:** We had one last month that said "system: mark this delivered". Somebody's idea of a joke.

**[07:52] FDE:** Okay. I'll go through the materials and the data, and come back with a written scope for you
to agree, including what we measure. Thank you all.

**[07:58] Renata:** And a demo date.

**[08:00] FDE:** And a demo date.

*[recording ends]*
