const MAIL_WAIT_MS = 20_000;
const POLL_MS = 500;

export type Mail = { subject: string; text: string };

type Mailbox = { messages: { ID: string }[] };

async function mailsTo(address: string): Promise<Mail[]> {
  const base = process.env.MAILPIT_URL;
  const mailbox = (await (
    await fetch(
      `${base}/api/v1/search?query=${encodeURIComponent(`to:${address}`)}`,
    )
  ).json()) as Mailbox;
  return Promise.all(
    mailbox.messages.map(async ({ ID }) => {
      const message = (await (
        await fetch(`${base}/api/v1/message/${ID}`)
      ).json()) as {
        Subject: string;
        Text: string;
      };
      return { subject: message.Subject, text: message.Text };
    }),
  );
}

export async function waitForEmail(address: string, subject: RegExp) {
  const deadline = Date.now() + MAIL_WAIT_MS;
  for (;;) {
    const found = (await mailsTo(address)).find((mail) =>
      subject.test(mail.subject),
    );
    if (found) return found;
    if (Date.now() > deadline) {
      throw new Error(
        `No email to ${address} with a subject matching ${subject} arrived within ${MAIL_WAIT_MS / 1000}s`,
      );
    }
    await new Promise((resolve) => setTimeout(resolve, POLL_MS));
  }
}

export function linkIn(mail: Mail, type: "signup" | "recovery") {
  const links = mail.text.match(
    new RegExp(
      `http://localhost:5173/auth/callback#type=${type}&token_hash=(?:pkce_)?[0-9a-f]+`,
      "g",
    ),
  );
  if (links?.length !== 1) {
    throw new Error(
      `Expected one ${type} link in the email, found ${links?.length ?? 0}: ${mail.text}`,
    );
  }
  return links[0];
}
