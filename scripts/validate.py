from common import ROOT,load
from configuration import validate
if __name__=='__main__':
    validate(load(ROOT/'config.json'),load(ROOT/'data/program-state.json',{}))
    print('Configuration valid; safety invariants enabled.')
