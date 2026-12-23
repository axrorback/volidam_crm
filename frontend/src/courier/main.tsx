import { setApp } from '../api/client'
import { mount } from '../mount'
import { App } from './App'

setApp('courier')
mount(<App />, '/courier')
