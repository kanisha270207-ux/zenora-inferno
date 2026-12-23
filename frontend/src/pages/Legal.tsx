import { Link } from 'react-router-dom'
import { Note } from '../components/ui'
import { useTitle } from '../hooks'

const PAGES = {
  terms: {
    title: 'Terms of Service',
    body: [
      [
        'What this is',
        'ZENORA INFERNO is a research and education tool. It simulates wildfires, estimates relative ignition risk and compares ways to allocate simulated resources.',
      ],
      [
        'What it is not',
        'It is not a fire warning, evacuation or incident management service. Its simulator has not been calibrated against real fires. Do not use it to make decisions about people’s safety. In an emergency, contact your local emergency services.',
      ],
      [
        'Your account',
        'Keep your sign-in details private and give accurate information. Administrators can disable accounts that misuse the service.',
      ],
      [
        'Your data',
        'You keep the rights to files you upload. Only upload data you are allowed to use, and follow the licence of each source.',
      ],
      [
        'Availability',
        'The service comes as it is, without a guarantee that it will always be available or that its results are correct.',
      ],
    ],
  },
  privacy: {
    title: 'Privacy Policy',
    body: [
      [
        'What is stored',
        'Your name, email, sign-in method, role, organisation, the profile picture and details you add, the dates you joined and last signed in, and a list of account actions. Your datasets, simulations, experiments, reports and copilot conversations are stored too.',
      ],
      [
        'Passwords',
        'With the open demo sign-in, your password is neither checked nor stored, so anyone using this computer can open any workspace by typing its email. With built-in accounts, only a scrambled form of your password is stored (a salted scrypt hash), in this app’s own database. If the operator has set up Firebase, Google handles passwords and Google sign-in instead, and this app never sees them.',
      ],
      [
        'Cookies',
        'One cookie keeps you signed in. It holds a random code that scripts in the page cannot read. Your last role and a menu preference are kept in your browser. There are no advertising or tracking cookies.',
      ],
      [
        'Who receives data',
        'Nobody, unless noted here. Google Firebase, if the operator uses it to sign you in. OpenStreetMap, which sees your IP address when you use the background map. If the operator has turned on the external copilot, Anthropic receives your questions and the records needed to answer them.',
      ],
      [
        'Who can see your work',
        'Only you, unless you share an experiment with your organisation. Administrators can see account details and activity.',
      ],
    ],
  },
}
export default function Legal({ page }: { page: keyof typeof PAGES }) {
  const p = PAGES[page]
  useTitle(p.title)
  return (
    <main className="mx-auto max-w-2xl px-5 py-10">
      <Link to="/login">
        <img src="/logo-full.png" alt="Zenora Inferno home" className="mb-6 w-40" />
      </Link>
      <h1>{p.title}</h1>
      <div className="my-6">
        <Note tone="warn">
          Draft for the operator of this site to complete with their name, contact details, retention periods and
          governing law. Have a lawyer review it before public launch.
        </Note>
      </div>
      <div className="prose-z">
        {p.body.map(([h, t]) => (
          <section key={h}>
            <h2>{h}</h2>
            <p className="mt-2">{t}</p>
          </section>
        ))}
      </div>
    </main>
  )
}
