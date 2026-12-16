"""Smoke/parity checks in a clean Python3.11 environment, no Torch dependency."""
import json
from pathlib import Path
import sys
import io
from unittest.mock import patch

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def main():
    threadpool_limits(limits=4)
    from rhdl_tier1.runtime import Tier1
    from streamlit.testing.v1 import AppTest
    tool=Tier1();expected=pd.read_csv(ROOT/'docs/tier1/parity_reference.csv')
    actual=tool.predict(tool.rows);cols=['predicted_size_nm','p_core_shell_structure','p_discoidal','p_spherical']
    np.testing.assert_allclose(actual[cols],expected[cols],rtol=0,atol=1e-8)
    from rhdl_tier1.ui import remote_prediction
    sample={k:tool.rows[0].get(k) for k in tool.fields}
    valid={'model_version':'rhdl-tier1-20261216','model_kind':'PFN209',
        'predictions':[{'predicted_size_nm':10.,'p_core_shell_structure':.1,'p_discoidal':.8,'p_spherical':.1}]}
    def fake_secret(k):return 'https://inference.example' if k.endswith('URL') else 'test-token-for-adapter-only'
    with patch('rhdl_tier1.ui.secret',side_effect=fake_secret):
        with patch('rhdl_tier1.ui.urlopen',return_value=io.BytesIO(json.dumps(valid).encode())):
            assert remote_prediction(sample).predicted_size_nm==10.
        invalid={**valid,'model_kind':'OtherModel'}
        with patch('rhdl_tier1.ui.urlopen',return_value=io.BytesIO(json.dumps(invalid).encode())):
            try:remote_prediction(sample)
            except ValueError:pass
            else:raise AssertionError('Different remote model was accepted')
    tests=[('forward','from rhdl_tier1.ui import render_forward\nrender_forward()', '运行Tier1预测'),
           ('inverse','from rhdl_tier1.ui import render_inverse\nrender_inverse()', '运行Tier1反向筛选')]
    for name,code,button in tests:
        at=AppTest.from_string(code,default_timeout=60).run()
        assert not list(at.exception),[x.message for x in at.exception]
        next(w for w in at.button if w.label==button).click().run()
        assert not list(at.exception),[x.message for x in at.exception]
        assert not list(at.error),[x.value for x in at.error]
    full=AppTest.from_file(str(ROOT/'app.py'),default_timeout=90).run()
    assert not list(full.exception),[x.message for x in full.exception]
    result=dict(status='PASS',python=sys.version.split()[0],original_recipes_checked=610,
        numpy_version=np.__version__,pandas_version=pd.__version__,
        forward_inverse_panels='PASS',existing_app_startup='PASS',Torch_required=False,
        max_size_difference_nm=float(abs(actual.predicted_size_nm-expected.predicted_size_nm).max()))
    result['remote_protocol_mock_checked']=True
    result['external_PFN_endpoint_tested']=False
    (ROOT/'docs/tier1/cloud_verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result),flush=True)


if __name__=='__main__':main()
