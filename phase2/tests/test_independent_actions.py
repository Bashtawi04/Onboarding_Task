"""A business prerequisite failure must not imply other actions are forbidden."""
import json
import unittest
from unittest.mock import patch
from contextlib import closing
import agent_cli as a
import test_conversation as conversation
from test_conversation import call, answer
from peoplehub import core

ACCOUNT={'new_hire_id':'NH-2609','kind':'account','note':'Requested account'}
LAPTOP={**ACCOUNT,'kind':'laptop','note':'Requested laptop'}

def intent(*kinds):
    return call('list_requested_it_items', {
        'items': [{'kind': k, 'evidence': k} for k in kinds],
        'needs_clarification': False,
    }, 'intent')

class IndependentActionsTests(unittest.TestCase):
    setUp=conversation.ConversationTests.setUp
    count=conversation.ConversationTests.count

    def prepare(self):
        self.state['actor']='E1007'
        self.state['messages'][-1]['content']='Please request an account and laptop for Joselito Reyes.'

    def test_refusal_then_early_final_checks_other_action_before_approval(self):
        self.prepare()
        before=self.count('it_requests')
        self.create.side_effect=[call('propose_it_request',ACCOUNT,'account'),
            answer('Both need a signed contract.'),intent('account','laptop'),answer('')]
        r=a.run_agent('T',self.state)
        self.assertEqual(r['status'],'awaiting_approval')
        self.assertEqual(r['pending']['args']['kind'],'laptop')
        self.assertEqual(self.count('it_requests'),before)
        self.state=json.loads(a.state_path('T').read_text())
        self.assertTrue(self.state['completion_checked'])
        self.assertEqual(a.resume('T',self.state,'approve','E1007',{})['status'],'done')
        self.assertEqual(self.count('it_requests'),before+1)
        with closing(core.connect()) as c:
            self.assertEqual(c.execute("SELECT count(*) FROM it_requests WHERE new_hire_id='NH-2609' AND kind='account'").fetchone()[0],0)

    def test_repeated_refused_action_does_not_recheck_eligibility(self):
        self.prepare()
        self.state['messages'][-1]['content']='Request an account for Joselito Reyes.'
        self.create.side_effect=[call('propose_it_request',ACCOUNT),answer('Stopped'),
            intent('account'),call('propose_it_request',ACCOUNT,'again'),answer('Contract must be signed.')]
        with patch.object(a,'prepare_proposal',wraps=a.prepare_proposal) as check:
            result=a.run_agent('T',self.state)
        self.assertEqual(check.call_count,1)
        self.assertEqual(result['status'],'done')
        self.assertIsNone(self.state['pending'])

    def test_single_blocked_request_can_finish_without_unrequested_laptop(self):
        self.prepare()
        self.state['messages'][-1]['content']='Request only an IT account for Joselito Reyes.'
        before=self.count('it_requests')
        self.create.side_effect=[call('propose_it_request',ACCOUNT),answer('Contract blocked'),intent('account'),answer('Contract must be signed.')]
        self.assertEqual(a.run_agent('T',self.state)['status'],'done')
        self.assertEqual(self.count('it_requests'),before)
        self.assertEqual(self.create.call_count,4)

    def test_forbidden_still_ends_without_completion_retry(self):
        self.prepare()
        self.create.side_effect=[call('propose_it_request',ACCOUNT)]
        with patch.object(a,'prepare_proposal',return_value=(None,{'error':'ERR_FORBIDDEN','message':'Access denied.'})):
            r=a.run_agent('T',self.state)
        self.assertIn('Access refused',r['message'])
        self.assertEqual(self.create.call_count,1)
        self.assertFalse(self.state.get('refused_actions'))
